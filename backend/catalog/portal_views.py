import json
import math
import secrets
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_http_methods
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2 import id_token as google_id_token

from accounts.models import DemoAccount
from accounts.schema import ACCESS_TOKEN_SALT, _account_from_request
from catalog.models import (
    BusinessProfile,
    Category,
    DeliveryZone,
    MultiVendorOrder,
    Product,
    ProductDeal,
    ProductVariation,
    Restaurant,
    RiderProfile,
    SingleVendorOrder,
    StoreConfiguration,
)
from catalog.services.rider_dispatch import RiderCandidate, rank_rider_candidates
from catalog.services.business_notifications import queue_business_event


_ACTIVE_ORDER_STATUSES = {
    "PENDING",
    "CONFIRMED",
    "PREPARING",
    "READY_FOR_PICKUP",
    "OUT_FOR_DELIVERY",
}
_STATUS_TRANSITIONS = {
    "PENDING": {"CONFIRMED", "CANCELLED"},
    "CONFIRMED": {"PREPARING", "CANCELLED"},
    "PREPARING": {"READY_FOR_PICKUP", "CANCELLED"},
    "READY_FOR_PICKUP": {"OUT_FOR_DELIVERY", "CANCELLED"},
    "OUT_FOR_DELIVERY": {"DELIVERED", "CANCELLED"},
    "DELIVERED": set(),
    "CANCELLED": set(),
}


def _response_error(message, status=400, code="BAD_REQUEST"):
    return JsonResponse({"error": {"code": code, "message": message}}, status=status)


def _json_body(request):
    try:
        body = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError("Request body must be valid JSON.") from None
    if not isinstance(body, dict):
        raise ValueError("Request body must be a JSON object.")
    return body


def _account_payload(account):
    profile = getattr(account, "business_profile", None)
    return {
        "token": signing.dumps(str(account.pk), salt=ACCESS_TOKEN_SALT),
        "user": {
            "name": account.name,
            "role": account.role,
            "businessName": profile.name if profile else "",
        },
    }


def _business_account(request):
    account = _account_from_request(request)
    if account is None:
        return None, _response_error(
            "Inicia sesión para continuar.", 401, "UNAUTHENTICATED"
        )
    if account.role != DemoAccount.Role.STORE:
        return None, _response_error(
            "Esta cuenta no tiene permisos de negocio.", 403, "FORBIDDEN"
        )
    try:
        return (account, account.business_profile), None
    except BusinessProfile.DoesNotExist:
        return None, _response_error(
            "La cuenta no tiene un negocio configurado.", 403, "BUSINESS_REQUIRED"
        )


def _decimal(value, name):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{name} debe ser un número válido.") from None
    if not result.is_finite() or result < 0:
        raise ValueError(f"{name} debe ser un número no negativo.")
    return result


def _boolean(value, name):
    if not isinstance(value, bool):
        raise ValueError(f"{name} debe ser verdadero o falso.")
    return value


def _slug_for(model, value):
    base = slugify(value)[:160] or "item"
    slug = base
    while model.objects.filter(slug=slug).exists():
        slug = f"{base}-{secrets.token_hex(3)}"
    return slug


def _serialize_product(product):
    variations = list(product.variations.all())
    return {
        "id": product.pk,
        "title": product.title,
        "description": product.description,
        "image": product.image,
        "categoryId": product.category_id,
        "categoryName": product.category.name,
        "isActive": product.is_active,
        "isOutOfStock": product.is_out_of_stock,
        "price": str(variations[0].price) if variations else "0",
        "variations": [
            {
                "id": variation.pk,
                "title": variation.title,
                "price": str(variation.price),
                "isActive": variation.is_active,
                "isOutOfStock": variation.is_out_of_stock,
            }
            for variation in variations
        ],
    }


def _serialize_offer(deal):
    variation = deal.variation
    product = variation.product
    return {
        "id": deal.pk,
        "title": deal.title,
        "productId": product.pk,
        "productName": product.title,
        "variationId": variation.pk,
        "variationName": variation.title,
        "section": deal.section,
        "discountType": deal.discount_type,
        "discountValue": str(deal.discount_value),
        "isActive": deal.is_active,
    }


def _order_source(order_id, business, lock=False):
    single_queryset = SingleVendorOrder.objects.filter(order_id=order_id)
    if lock:
        single_queryset = single_queryset.select_for_update()
    single = single_queryset.first()
    if single is not None:
        if single.business_id == business.pk or (
            business.mode == BusinessProfile.Mode.SINGLE
            and single.business_id is None
        ):
            return "single", single
        return None, None
    multi_queryset = MultiVendorOrder.objects.filter(
        order_id=order_id, business=business
    )
    if lock:
        multi_queryset = multi_queryset.select_for_update()
    multi = multi_queryset.first()
    return ("multi", multi) if multi else (None, None)


def _serialize_order(order, source):
    rider = order.assigned_rider.account if order.assigned_rider_id else None
    return {
        "id": order.order_id,
        "source": source,
        "status": order.status,
        "customerName": order.customer.name,
        "customerEmail": order.customer.identifier,
        "amount": str(order.order_amount),
        "deliveryCharges": str(order.delivery_charges),
        "tipping": str(order.tipping),
        "taxationAmount": str(order.taxation_amount),
        "paymentStatus": order.payment_status,
        "currency": order.currency,
        "exchangeRateToUsd": (
            str(order.exchange_rate_to_usd)
            if order.exchange_rate_to_usd is not None
            else None
        ),
        "isPickedUp": order.is_picked_up,
        "paymentMethod": order.payment_method,
        "address": order.address,
        "items": order.items,
        "instructions": order.instructions,
        "createdAt": order.created_at.isoformat(),
        "rider": (
            {"id": str(rider.pk), "name": rider.name, "phone": rider.phone}
            if rider
            else None
        ),
    }


def _serialize_rider(profile):
    account = profile.account
    return {
        "id": str(account.pk),
        "name": account.name,
        "identifier": account.identifier,
        "phone": account.phone,
        "zoneId": profile.zone_id,
        "zoneName": profile.zone.title if profile.zone_id else "",
        "vehicleType": profile.vehicle_type,
        "isAvailable": profile.is_available,
        "latitude": float(profile.latitude) if profile.latitude is not None else None,
        "longitude": float(profile.longitude) if profile.longitude is not None else None,
    }


def _coordinate(address, key):
    value = address.get(key)
    if value is None and isinstance(address.get("location"), dict):
        value = address["location"].get(key)
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _input_coordinate(body, key):
    value = body.get(key)
    if value in (None, ""):
        return None
    try:
        coordinate = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{key} debe ser una coordenada válida.") from None
    maximum = Decimal("90") if key == "latitude" else Decimal("180")
    if not coordinate.is_finite() or not -maximum <= coordinate <= maximum:
        raise ValueError(f"{key} está fuera de rango.")
    return coordinate


def _distance_km(lat1, lon1, lat2, lon2):
    earth_radius_km = 6371
    lat1, lon1, lat2, lon2 = map(math.radians, (lat1, lon1, lat2, lon2))
    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1
    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    return 2 * earth_radius_km * math.asin(math.sqrt(haversine))


def _dispatch_origin(business, fallback_address):
    coordinates = None
    if business.restaurant_id:
        coordinates = (business.restaurant.location or {}).get("coordinates")
    if not coordinates:
        configured = business.delivery_settings.get("pickupCoordinates")
        if isinstance(configured, dict):
            latitude = _coordinate(configured, "latitude")
            longitude = _coordinate(configured, "longitude")
            if latitude is not None and longitude is not None:
                return latitude, longitude
        elif isinstance(configured, (list, tuple)) and len(configured) >= 2:
            try:
                return float(configured[1]), float(configured[0])
            except (TypeError, ValueError):
                pass
        return (
            _coordinate(fallback_address, "latitude"),
            _coordinate(fallback_address, "longitude"),
        )
    if isinstance(coordinates, (list, tuple)) and len(coordinates) >= 2:
        try:
            return float(coordinates[1]), float(coordinates[0])
        except (TypeError, ValueError):
            pass
    return (
        _coordinate(fallback_address, "latitude"),
        _coordinate(fallback_address, "longitude"),
    )


def _assign_best_rider(order, business):
    order_model = type(order)
    order = order_model.objects.select_for_update().get(pk=order.pk)
    if order.status in {"DELIVERED", "CANCELLED"}:
        raise ValueError("El pedido ya finalizó.")
    if order.assigned_rider_id:
        return order.assigned_rider
    if business.delivery_zone_id is None:
        raise ValueError("Configura una zona de entrega antes de asignar repartidores.")
    latitude, longitude = _dispatch_origin(business, order.address)
    if latitude is None or longitude is None:
        raise ValueError("El pedido no contiene coordenadas de entrega.")

    profiles = list(
        RiderProfile.objects.select_for_update()
        .select_related("account", "zone")
        .filter(
            business=business,
            zone=business.delivery_zone,
            account__is_active=True,
            is_available=True,
        )
    )
    candidates = []
    profiles_by_id = {}
    for profile in profiles:
        if profile.latitude is None or profile.longitude is None:
            continue
        distance = _distance_km(
            latitude,
            longitude,
            float(profile.latitude),
            float(profile.longitude),
        )
        speed_kmh = {"bicycle": 12, "motorbike": 25, "car": 30}.get(
            profile.vehicle_type, 0
        )
        if not speed_kmh:
            continue
        candidate = RiderCandidate(
            rider_id=str(profile.account_id),
            vehicle_type=profile.vehicle_type,
            distance_km=distance,
            eta_minutes=distance / speed_kmh * 60,
            zone_id=str(profile.zone_id),
        )
        candidates.append(candidate)
        profiles_by_id[candidate.rider_id] = profile

    ranked = rank_rider_candidates(
        candidates,
        zone_id=str(business.delivery_zone_id),
    )
    if not ranked:
        raise LookupError("No hay repartidores disponibles en la zona del pedido.")
    selected = profiles_by_id[ranked[0].rider_id]
    order.assigned_rider = selected
    order.save(update_fields=["assigned_rider"])
    selected.is_available = False
    selected.save(update_fields=["is_available", "updated_at"])
    return selected


def _google_business_account(id_token):
    client_id = settings.GOOGLE_CLIENT_ID
    if not client_id:
        raise ValueError(
            "Google login no está configurado. Define GOOGLE_CLIENT_ID en backend/.env."
        )
    try:
        claims = google_id_token.verify_oauth2_token(
            id_token, GoogleAuthRequest(), client_id
        )
    except (GoogleAuthError, ValueError) as error:
        raise PermissionError("El token de Google no es válido o expiró.") from error
    email = (claims.get("email") or "").strip().lower()
    if (
        not claims.get("sub")
        or not email
        or claims.get("email_verified") not in (True, "true")
    ):
        raise PermissionError("Google debe proporcionar un correo verificado.")
    account = DemoAccount.objects.filter(
        identifier__iexact=email,
        role=DemoAccount.Role.STORE,
        is_active=True,
    ).first()
    if account is None:
        raise PermissionError(
            "No existe un negocio asociado a esta cuenta de Google."
        )
    return account


@require_http_methods(["POST"])
def portal_auth(request, action):
    try:
        body = _json_body(request)
        if action == "login":
            identifier = (body.get("identifier") or "").strip().lower()
            password = body.get("password") or ""
            account = DemoAccount.objects.filter(
                identifier__iexact=identifier,
                role=DemoAccount.Role.STORE,
                is_active=True,
            ).first()
            if account is None or not check_password(
                password, account.password_hash
            ):
                return _response_error(
                    "Correo o contraseña incorrectos.", 401, "UNAUTHENTICATED"
                )
            if not hasattr(account, "business_profile"):
                return _response_error(
                    "Esta cuenta aún no tiene un negocio configurado.",
                    403,
                    "BUSINESS_REQUIRED",
                )
            return JsonResponse(_account_payload(account))

        if action == "register":
            identifier = (body.get("identifier") or "").strip().lower()
            name = (body.get("name") or "").strip()[:120]
            business_name = (body.get("businessName") or "").strip()[:160]
            password = body.get("password") or ""
            mode = (body.get("mode") or "").upper()
            if mode not in BusinessProfile.Mode.values:
                raise ValueError("Selecciona el modo monovendedor o multivendedor.")
            if not name or not business_name:
                raise ValueError("El nombre de la persona y del negocio son obligatorios.")
            try:
                validate_email(identifier)
            except ValidationError:
                raise ValueError("Ingresa un correo electrónico válido.") from None
            if len(password) < 8:
                raise ValueError("La contraseña debe tener al menos 8 caracteres.")
            with transaction.atomic():
                if DemoAccount.objects.filter(identifier__iexact=identifier).exists():
                    return _response_error(
                        "Ya existe una cuenta con ese correo.", 409, "ACCOUNT_EXISTS"
                    )
                if (
                    mode == BusinessProfile.Mode.SINGLE
                    and BusinessProfile.objects.filter(mode=mode).exists()
                ):
                    return _response_error(
                        "Ya hay un negocio monovendedor configurado.",
                        409,
                        "SINGLE_BUSINESS_EXISTS",
                    )
                account = DemoAccount.objects.create(
                    identifier=identifier,
                    role=DemoAccount.Role.STORE,
                    mode=mode,
                    password_hash=make_password(password),
                    name=name,
                )
                restaurant = None
                if mode == BusinessProfile.Mode.MULTI:
                    restaurant = Restaurant.objects.create(
                        name=business_name,
                        slug=_slug_for(Restaurant, business_name),
                    )
                business = BusinessProfile.objects.create(
                    owner=account,
                    name=business_name,
                    mode=mode,
                    restaurant=restaurant,
                )
                if mode == BusinessProfile.Mode.SINGLE:
                    Product.objects.filter(
                        business__isnull=True,
                        category__restaurant__isnull=True,
                    ).update(business=business)
            return JsonResponse(_account_payload(account), status=201)

        if action == "google":
            account = _google_business_account(body.get("idToken") or "")
            return JsonResponse(_account_payload(account))
        return _response_error("Ruta de autenticación desconocida.", 404, "NOT_FOUND")
    except ValueError as error:
        return _response_error(str(error))
    except IntegrityError:
        return _response_error(
            "No se pudo registrar la cuenta; revisa si el correo ya está en uso.",
            409,
            "ACCOUNT_EXISTS",
        )


@require_http_methods(["GET"])
def portal_session(request):
    account = _account_from_request(request)
    if account is None or account.role != DemoAccount.Role.STORE:
        return _response_error("Inicia sesión para continuar.", 401, "UNAUTHENTICATED")
    if not hasattr(account, "business_profile"):
        return _response_error("Negocio no configurado.", 403, "BUSINESS_REQUIRED")
    return JsonResponse(_account_payload(account))


def _product_queryset(business):
    return (
        Product.objects.select_related("category")
        .prefetch_related("variations")
        .filter(business=business)
        .order_by("sort_order", "title")
    )


@require_http_methods(["GET", "POST"])
def portal_products(request):
    auth, error = _business_account(request)
    if error:
        return error
    _, business = auth
    if request.method == "GET":
        return JsonResponse({"products": [_serialize_product(p) for p in _product_queryset(business)]})
    try:
        body = _json_body(request)
        title = (body.get("title") or "").strip()[:160]
        category_name = (body.get("categoryName") or "").strip()[:120]
        if not title or not category_name:
            raise ValueError("El producto y su categoría son obligatorios.")
        price = _decimal(body.get("price"), "El precio")
        if price == 0:
            raise ValueError("El precio debe ser mayor que cero.")
        with transaction.atomic():
            if business.mode == BusinessProfile.Mode.MULTI:
                category, _ = Category.objects.get_or_create(
                    restaurant=business.restaurant,
                    slug=slugify(category_name)[:120],
                    defaults={"name": category_name},
                )
            else:
                category, _ = Category.objects.get_or_create(
                    restaurant=None,
                    slug=slugify(category_name)[:120],
                    defaults={"name": category_name},
                )
            product = Product.objects.create(
                business=business,
                category=category,
                title=title,
                slug=_slug_for(Product, title),
                description=(body.get("description") or "").strip(),
                image=(body.get("image") or "").strip(),
            )
            ProductVariation.objects.create(
                product=product,
                title=(body.get("variationName") or "Regular").strip()[:120],
                price=price,
            )
        queue_business_event(
            business,
            "catalog",
            "Catálogo actualizado",
            f"Se agregó el producto {product.title}.",
            {"productId": product.pk, "screen": "products"},
        )
        return JsonResponse({"product": _serialize_product(product)}, status=201)
    except ValueError as error:
        return _response_error(str(error))
    except IntegrityError:
        return _response_error(
            "No se pudo guardar el producto; revisa el nombre de la categoría.",
            409,
            "PRODUCT_CONFLICT",
        )


@require_http_methods(["GET", "PUT", "DELETE"])
def portal_product_detail(request, product_id):
    auth, error = _business_account(request)
    if error:
        return error
    _, business = auth
    product = _product_queryset(business).filter(pk=product_id).first()
    if product is None:
        return _response_error("Producto no encontrado.", 404, "NOT_FOUND")
    if request.method == "GET":
        return JsonResponse({"product": _serialize_product(product)})
    if request.method == "DELETE":
        product_title = product.title
        product.delete()
        queue_business_event(
            business,
            "catalog",
            "Catálogo actualizado",
            f"Se eliminó el producto {product_title}.",
            {"productId": product_id, "screen": "products"},
        )
        return JsonResponse({"deleted": True})
    try:
        body = _json_body(request)
        price = _decimal(body["price"], "El precio") if "price" in body else None
        if price == 0:
            raise ValueError("El precio debe ser mayor que cero.")
        if "title" in body:
            title = (body["title"] or "").strip()[:160]
            if not title:
                raise ValueError("El nombre del producto no puede estar vacío.")
            product.title = title
            product.slug = _slug_for(Product, title)
        for field, attr in (
            ("description", "description"),
            ("image", "image"),
        ):
            if field in body:
                setattr(product, attr, body[field])
        if "isActive" in body:
            product.is_active = _boolean(body["isActive"], "isActive")
        if "isOutOfStock" in body:
            product.is_out_of_stock = _boolean(
                body["isOutOfStock"], "isOutOfStock"
            )
        product.save()
        if price is not None:
            variation = product.variations.first()
            if variation is None:
                ProductVariation.objects.create(
                    product=product, title="Regular", price=price
                )
            else:
                variation.price = price
                variation.save(update_fields=["price"])
        queue_business_event(
            business,
            "catalog",
            "Catálogo actualizado",
            f"Se actualizó el producto {product.title}.",
            {"productId": product.pk, "screen": "products"},
        )
        return JsonResponse({"product": _serialize_product(product)})
    except ValueError as error:
        return _response_error(str(error))


@require_http_methods(["GET", "POST"])
def portal_offers(request):
    auth, error = _business_account(request)
    if error:
        return error
    _, business = auth
    if request.method == "GET":
        deals = ProductDeal.objects.select_related(
            "variation__product"
        ).filter(variation__product__business=business)
        return JsonResponse({"offers": [_serialize_offer(deal) for deal in deals]})
    try:
        body = _json_body(request)
        variation = ProductVariation.objects.select_related("product").filter(
            pk=body.get("variationId"), product__business=business
        ).first()
        if variation is None:
            raise ValueError("Selecciona una variación válida de tu catálogo.")
        discount_type = body.get("discountType", ProductDeal.DiscountType.PERCENTAGE)
        if discount_type not in ProductDeal.DiscountType.values:
            raise ValueError("Tipo de descuento no válido.")
        section = body.get("section", ProductDeal.Section.NEW_OFFERS)
        if section not in ProductDeal.Section.values:
            raise ValueError("Sección de oferta no válida.")
        discount_value = _decimal(body.get("discountValue"), "El descuento")
        if discount_value <= 0:
            raise ValueError("El descuento debe ser mayor que cero.")
        if (
            discount_type == ProductDeal.DiscountType.PERCENTAGE
            and discount_value > 100
        ):
            raise ValueError("El descuento porcentual no puede superar el 100%.")
        deal = ProductDeal.objects.update_or_create(
            variation=variation,
            defaults={
                "title": (body.get("title") or "").strip()[:120],
                "section": section,
                "discount_type": discount_type,
                "discount_value": discount_value,
                "is_active": _boolean(body.get("isActive", True), "isActive"),
            },
        )[0]
        queue_business_event(
            business,
            "catalog",
            "Oferta actualizada",
            f"Se actualizó la oferta de {variation.product.title}.",
            {"productId": variation.product_id, "screen": "offers"},
        )
        return JsonResponse({"offer": _serialize_offer(deal)}, status=201)
    except ValueError as error:
        return _response_error(str(error))


@require_http_methods(["PUT", "DELETE"])
def portal_offer_detail(request, offer_id):
    auth, error = _business_account(request)
    if error:
        return error
    _, business = auth
    deal = ProductDeal.objects.filter(
        pk=offer_id, variation__product__business=business
    ).first()
    if deal is None:
        return _response_error("Oferta no encontrada.", 404, "NOT_FOUND")
    if request.method == "DELETE":
        product = deal.variation.product
        deal.delete()
        queue_business_event(
            business,
            "catalog",
            "Oferta actualizada",
            f"Se eliminó la oferta de {product.title}.",
            {"productId": product.pk, "screen": "offers"},
        )
        return JsonResponse({"deleted": True})
    try:
        body = _json_body(request)
        if "title" in body:
            deal.title = (body["title"] or "").strip()[:120]
        if "section" in body:
            if body["section"] not in ProductDeal.Section.values:
                raise ValueError("Sección de oferta no válida.")
            deal.section = body["section"]
        if "discountType" in body:
            if body["discountType"] not in ProductDeal.DiscountType.values:
                raise ValueError("Tipo de descuento no válido.")
            deal.discount_type = body["discountType"]
        if "discountValue" in body:
            value = _decimal(body["discountValue"], "El descuento")
            if value <= 0:
                raise ValueError("El descuento debe ser mayor que cero.")
            deal.discount_value = value
        if "isActive" in body:
            deal.is_active = _boolean(body["isActive"], "isActive")
        if (
            deal.discount_type == ProductDeal.DiscountType.PERCENTAGE
            and deal.discount_value > 100
        ):
            raise ValueError("El descuento porcentual no puede superar el 100%.")
        deal.save()
        queue_business_event(
            business,
            "catalog",
            "Oferta actualizada",
            f"Se actualizó la oferta de {deal.variation.product.title}.",
            {"productId": deal.variation.product_id, "screen": "offers"},
        )
        return JsonResponse({"offer": _serialize_offer(deal)})
    except ValueError as error:
        return _response_error(str(error))


@require_http_methods(["GET"])
def portal_orders(request):
    auth, error = _business_account(request)
    if error:
        return error
    _, business = auth
    single_orders = SingleVendorOrder.objects.select_related(
        "customer", "assigned_rider__account"
    ).filter(business=business)
    if business.mode == BusinessProfile.Mode.SINGLE:
        single_orders = SingleVendorOrder.objects.select_related(
            "customer", "assigned_rider__account"
        ).filter(Q(business=business) | Q(business__isnull=True))
    orders = [
        _serialize_order(order, "single")
        for order in single_orders
    ]
    if business.mode == BusinessProfile.Mode.MULTI:
        orders.extend(
            _serialize_order(order, "multi")
            for order in MultiVendorOrder.objects.select_related(
                "customer", "assigned_rider__account"
            ).filter(business=business)
        )
    orders.sort(key=lambda order: order["createdAt"], reverse=True)
    return JsonResponse({"orders": orders})


@require_http_methods(["PATCH", "POST"])
def portal_order_detail(request, order_id, action=None):
    auth, error = _business_account(request)
    if error:
        return error
    _, business = auth
    source, order = _order_source(order_id, business)
    if order is None:
        return _response_error("Pedido no encontrado.", 404, "NOT_FOUND")
    if action == "assign-best-rider":
        if order.status in {"DELIVERED", "CANCELLED"}:
            return _response_error("El pedido ya finalizó.", 409, "INVALID_STATUS")
        try:
            with transaction.atomic():
                rider = _assign_best_rider(order, business)
                order.assigned_rider = rider
            queue_business_event(
                business,
                "rider_assignment",
                "Repartidor asignado",
                f"Se asignó {rider.account.name} al pedido {order.order_id}.",
                {"orderId": order.order_id, "screen": "orders"},
            )
            return JsonResponse(
                {
                    "order": _serialize_order(order, source),
                    "assignedRider": _serialize_rider(rider),
                }
            )
        except ValueError as error:
            return _response_error(str(error), 409, "DISPATCH_UNAVAILABLE")
        except LookupError as error:
            return _response_error(str(error), 409, "NO_RIDER_AVAILABLE")

    if request.method != "PATCH":
        return _response_error("Método no permitido.", 405, "METHOD_NOT_ALLOWED")
    try:
        body = _json_body(request)
        status_value = body.get("status")
        status = status_value.upper() if isinstance(status_value, str) else None
        payment_value = body.get("paymentStatus")
        payment_status = (
            payment_value.upper() if isinstance(payment_value, str) else None
        )
        if status is None and payment_status is None:
            raise ValueError("Indica un estado de pedido o de pago.")
        if status is not None and status not in _STATUS_TRANSITIONS:
            raise ValueError("Estado de pedido no válido.")
        if payment_status is not None and payment_status not in {"PAID", "FAILED"}:
            raise ValueError("Estado de pago no válido.")
        with transaction.atomic():
            source, order = _order_source(order_id, business, lock=True)
            if order is None:
                return _response_error("Pedido no encontrado.", 404, "NOT_FOUND")
            updated_fields = []
            if status is not None:
                if status not in _STATUS_TRANSITIONS.get(order.status, set()):
                    return _response_error(
                        f"No se puede cambiar de {order.status} a {status}.",
                        409,
                        "INVALID_STATUS_TRANSITION",
                    )
                order.status = status
                updated_fields.append("status")
            if payment_status is not None:
                if order.payment_status != "PENDING":
                    return _response_error(
                        "El pago ya fue registrado.",
                        409,
                        "PAYMENT_ALREADY_RECORDED",
                    )
                order.payment_status = payment_status
                updated_fields.append("payment_status")
            if updated_fields:
                order.save(update_fields=updated_fields)
            if status in {"DELIVERED", "CANCELLED"} and order.assigned_rider_id:
                rider = RiderProfile.objects.select_for_update().get(
                    pk=order.assigned_rider_id
                )
                rider.is_available = True
                rider.save(update_fields=["is_available", "updated_at"])
        if status is not None:
            queue_business_event(
                business,
                "order_status",
                "Pedido actualizado",
                f"El pedido {order.order_id} cambió a {status}.",
                {"orderId": order.order_id, "status": status, "screen": "orders"},
            )
        if payment_status is not None:
            queue_business_event(
                business,
                "payment",
                "Pago actualizado",
                f"El pago del pedido {order.order_id} figura como {payment_status.lower()}.",
                {
                    "orderId": order.order_id,
                    "paymentStatus": payment_status,
                    "screen": "orders",
                },
            )
        return JsonResponse({"order": _serialize_order(order, source)})
    except ValueError as error:
        return _response_error(str(error))


@require_http_methods(["GET", "POST"])
def portal_riders(request):
    auth, error = _business_account(request)
    if error:
        return error
    _, business = auth
    if request.method == "GET":
        profiles = RiderProfile.objects.select_related(
            "account", "zone"
        ).filter(business=business)
        return JsonResponse({"riders": [_serialize_rider(profile) for profile in profiles]})
    try:
        body = _json_body(request)
        name = (body.get("name") or "").strip()[:120]
        identifier = (body.get("identifier") or "").strip().lower()
        password = body.get("password") or ""
        vehicle_type = body.get("vehicleType") or ""
        if not name or not identifier:
            raise ValueError("Nombre y correo del repartidor son obligatorios.")
        try:
            validate_email(identifier)
        except ValidationError:
            raise ValueError("Ingresa un correo válido para el repartidor.") from None
        if len(password) < 8:
            raise ValueError("La contraseña debe tener al menos 8 caracteres.")
        if vehicle_type not in RiderProfile.VehicleType.values:
            raise ValueError("Selecciona una bicicleta, motocicleta o automóvil.")
        is_available = _boolean(body.get("isAvailable", False), "isAvailable")
        latitude = _input_coordinate(body, "latitude")
        longitude = _input_coordinate(body, "longitude")
        if is_available and (latitude is None or longitude is None):
            raise ValueError(
                "Un repartidor disponible debe tener latitud y longitud configuradas."
            )
        zone = business.delivery_zone
        with transaction.atomic():
            account = DemoAccount.objects.create(
                identifier=identifier,
                role=DemoAccount.Role.RIDER,
                mode=business.owner.mode,
                password_hash=make_password(password),
                name=name,
                phone=(body.get("phone") or "").strip()[:32],
            )
            profile = RiderProfile.objects.create(
                account=account,
                business=business,
                zone=zone,
                vehicle_type=vehicle_type,
                is_available=is_available,
                latitude=latitude,
                longitude=longitude,
            )
        return JsonResponse({"rider": _serialize_rider(profile)}, status=201)
    except ValueError as error:
        return _response_error(str(error))
    except IntegrityError:
        return _response_error(
            "Ya existe una cuenta con ese correo.", 409, "ACCOUNT_EXISTS"
        )


@require_http_methods(["PUT"])
def portal_rider_detail(request, rider_id):
    auth, error = _business_account(request)
    if error:
        return error
    _, business = auth
    profile = RiderProfile.objects.select_related("account", "zone").filter(
        account_id=rider_id, business=business
    ).first()
    if profile is None:
        return _response_error("Repartidor no encontrado.", 404, "NOT_FOUND")
    try:
        body = _json_body(request)
        name = (body.get("name") or "").strip()[:120] if "name" in body else None
        phone = (body.get("phone") or "").strip()[:32] if "phone" in body else None
        vehicle_type = body.get("vehicleType")
        if vehicle_type is not None:
            if vehicle_type not in RiderProfile.VehicleType.values:
                raise ValueError("Tipo de vehículo no válido.")
        available = (
            _boolean(body["isAvailable"], "isAvailable")
            if "isAvailable" in body
            else None
        )
        coordinates = {
            field: _input_coordinate(body, field)
            for field in ("latitude", "longitude")
            if field in body
        }
        with transaction.atomic():
            if available:
                has_active_order = (
                    SingleVendorOrder.objects.filter(
                        assigned_rider=profile,
                        status__in=_ACTIVE_ORDER_STATUSES,
                    ).exists()
                    or MultiVendorOrder.objects.filter(
                        assigned_rider=profile,
                        status__in=_ACTIVE_ORDER_STATUSES,
                    ).exists()
                )
                if has_active_order:
                    raise ValueError("El repartidor tiene un pedido activo asignado.")
            if name is not None:
                profile.account.name = name
            if phone is not None:
                profile.account.phone = phone
            if name is not None or phone is not None:
                profile.account.save(update_fields=["name", "phone"])
            if vehicle_type is not None:
                profile.vehicle_type = vehicle_type
            if available is not None:
                profile.is_available = available
            for field, value in coordinates.items():
                setattr(profile, field, value)
            profile.save()
        return JsonResponse({"rider": _serialize_rider(profile)})
    except ValueError as error:
        return _response_error(str(error))


def _settings_payload(business):
    settings_data = {
        "businessName": business.name,
        "mode": business.mode,
        "deliveryZoneId": business.delivery_zone_id,
        "deliveryZoneName": business.delivery_zone.title if business.delivery_zone_id else "",
        "deliverySettings": business.delivery_settings,
    }
    if business.mode == BusinessProfile.Mode.SINGLE:
        configuration = StoreConfiguration.objects.filter(pk=1).first()
        if configuration:
            settings_data.update(
                {
                    "currency": "CRC",
                    "currencySymbol": "₡",
                    "deliveryRate": str(configuration.delivery_rate),
                }
            )
    elif business.restaurant_id:
        configuration = StoreConfiguration.objects.filter(pk=1).first()
        configured_rate = business.delivery_settings.get("deliveryRate")
        if configured_rate is not None:
            delivery_rate = configured_rate
        elif configuration:
            delivery_rate = configuration.delivery_rate
        else:
            delivery_rate = 0
        settings_data.update(
            {
                "minimumOrder": str(business.restaurant.minimum_order),
                "deliveryTime": business.restaurant.delivery_time,
                "freeDelivery": business.restaurant.free_delivery,
                "isAvailable": business.restaurant.is_available,
                "deliveryRate": str(delivery_rate),
            }
        )
    return settings_data


@require_http_methods(["GET", "PUT"])
def portal_settings(request):
    auth, error = _business_account(request)
    if error:
        return error
    _, business = auth
    if request.method == "GET":
        return JsonResponse(
            {
                "settings": _settings_payload(business),
                "zones": list(
                    DeliveryZone.objects.filter(is_active=True).values("id", "title")
                ),
            }
        )
    try:
        body = _json_body(request)
        with transaction.atomic():
            if "businessName" in body:
                name = (body["businessName"] or "").strip()[:160]
                if not name:
                    raise ValueError("El nombre del negocio no puede estar vacío.")
                business.name = name
                if business.restaurant_id:
                    business.restaurant.name = name
            if "deliveryZoneId" in body:
                zone_id = body["deliveryZoneId"]
                if zone_id in ("", None):
                    business.delivery_zone = None
                else:
                    business.delivery_zone = DeliveryZone.objects.filter(
                        pk=zone_id, is_active=True
                    ).first()
                    if business.delivery_zone is None:
                        raise ValueError("La zona de entrega seleccionada no existe.")
            if "deliverySettings" in body:
                if not isinstance(body["deliverySettings"], dict):
                    raise ValueError("Los ajustes de entrega deben ser un objeto.")
                business.delivery_settings = body["deliverySettings"]

            configuration = None
            restaurant = business.restaurant if business.restaurant_id else None
            if business.mode == BusinessProfile.Mode.SINGLE:
                configuration, _ = StoreConfiguration.objects.get_or_create(pk=1)
                if "deliveryRate" in body:
                    configuration.delivery_rate = _decimal(
                        body["deliveryRate"], "La tarifa de entrega"
                    )
                if "currency" in body:
                    currency = (body["currency"] or "").strip().upper()
                    if currency != "CRC":
                        raise ValueError(
                            "La moneda base de los pedidos es CRC; USD es solo una moneda de visualización."
                        )
                    configuration.currency = "CRC"
                if "currencySymbol" in body:
                    symbol = (body["currencySymbol"] or "").strip()
                    if symbol != "₡":
                        raise ValueError("El símbolo de la moneda base es ₡.")
                    configuration.currency_symbol = "₡"
                configuration.save()
            elif restaurant:
                delivery_settings = business.delivery_settings.copy()
                if "deliveryRate" in body:
                    delivery_settings["deliveryRate"] = str(
                        _decimal(body["deliveryRate"], "La tarifa de entrega")
                    )
                    business.delivery_settings = delivery_settings
                if "minimumOrder" in body:
                    restaurant.minimum_order = _decimal(
                        body["minimumOrder"], "El pedido mínimo"
                    )
                if "deliveryTime" in body:
                    try:
                        delivery_time = int(body["deliveryTime"])
                    except (TypeError, ValueError):
                        raise ValueError(
                            "El tiempo de entrega debe ser un entero."
                        ) from None
                    if not 5 <= delivery_time <= 240:
                        raise ValueError(
                            "El tiempo de entrega debe estar entre 5 y 240 minutos."
                        )
                    restaurant.delivery_time = delivery_time
                if "freeDelivery" in body:
                    restaurant.free_delivery = _boolean(
                        body["freeDelivery"], "freeDelivery"
                    )
                if "isAvailable" in body:
                    restaurant.is_available = _boolean(
                        body["isAvailable"], "isAvailable"
                    )
                restaurant.save()

            business.save()
            if "deliveryZoneId" in body:
                RiderProfile.objects.filter(business=business).update(
                    zone=business.delivery_zone
                )
            return JsonResponse({"settings": _settings_payload(business)})
    except ValueError as error:
        return _response_error(str(error))
