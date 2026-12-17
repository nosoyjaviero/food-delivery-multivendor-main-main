from math import asin, cos, radians, sin, sqrt
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

import graphene
from django.conf import settings
from django.core import signing
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.utils import timezone
from graphene.types.generic import GenericScalar
from graphql import GraphQLError

from accounts.models import DemoAccount
from .models import (
    Banner,
    Category,
    Cuisine,
    DeliveryZone,
    MultiVendorOrder,
    Product,
    ProductDeal,
    ProductVariation,
    Restaurant,
    SingleVendorCart,
    SingleVendorOrder,
    ShopType as StoreShopType,
    StoreConfiguration,
)


# ---------------------------------------------------------------------------
# Enums & Inputs requeridos por el Admin Dashboard y Storefront
# ---------------------------------------------------------------------------


class UserTypeEnum(graphene.Enum):
    ALL = "ALL"
    USER = "USER"
    VENDOR = "VENDOR"
    RESTAURANT = "RESTAURANT"
    RIDER = "RIDER"
    ADMIN = "ADMIN"


class OrderTypeEnum(graphene.Enum):
    ALL = "ALL"
    DELIVERY = "DELIVERY"
    PICKUP = "PICKUP"


class PaymentMethodEnum(graphene.Enum):
    ALL = "ALL"
    COD = "COD"
    CARD = "CARD"
    STRIPE = "STRIPE"
    PAYPAL = "PAYPAL"
    WALLET = "WALLET"


class FetchShopTypeFilter(graphene.InputObjectType):
    search = graphene.String()
    is_active = graphene.Boolean(name="isActive")


class PaginationInput(graphene.InputObjectType):
    page = graphene.Int()
    page_no = graphene.Int(name="pageNo")
    limit = graphene.Int()
    page_size = graphene.Int(name="pageSize")
    rows_per_page = graphene.Int(name="rowsPerPage")


class DateFilterInput(graphene.InputObjectType):
    starting_date_snake = graphene.String(name="starting_date")
    ending_date_snake = graphene.String(name="ending_date")
    starting_date = graphene.String(name="startingDate")
    ending_date = graphene.String(name="endingDate")
    start_date = graphene.String(name="startDate")
    end_date = graphene.String(name="endDate")


class FiltersInput(graphene.InputObjectType):
    search = graphene.String()
    status = graphene.String()
    user_type = graphene.String(name="userType")
    page = graphene.Int()
    limit = graphene.Int()


class SingleUserSupportTicketsInput(graphene.InputObjectType):
    user_id = graphene.ID(name="userId")
    filters = graphene.InputField(FiltersInput)
    status = graphene.String()
    page = graphene.Int()
    limit = graphene.Int()
    search = graphene.String()


class CartAddonInput(graphene.InputObjectType):
    id = graphene.ID(name="_id")
    options = graphene.List(graphene.ID)


class CartVariationInput(graphene.InputObjectType):
    id = graphene.ID(name="_id", required=True)
    addons = graphene.List(CartAddonInput)
    count = graphene.Int(required=True)


class CartFoodInput(graphene.InputObjectType):
    id = graphene.ID(name="_id", required=True)
    category_id = graphene.ID(name="categoryId")
    variation = graphene.InputField(CartVariationInput, required=True)


class CartInput(graphene.InputObjectType):
    food = graphene.List(CartFoodInput, required=True)


class UpdateCartCountInput(graphene.InputObjectType):
    variation_id = graphene.ID(name="variation_id", required=True)
    food_id = graphene.ID(name="foodId", required=True)
    category_id = graphene.ID(name="categoryId")
    variation = graphene.ID(name="variationId", required=True)
    action = graphene.String(required=True)
    count = graphene.Int(required=True)


class ScheduleDataInput(graphene.InputObjectType):
    class Meta:
        name = "ScheduleData"

    is_scheduled = graphene.Boolean(name="isScheduled")
    day_id = graphene.ID(name="dayId")
    schedule_time_id = graphene.ID(name="scheduleTimeId")


class PaginationMetaType(graphene.ObjectType):
    total = graphene.Int()
    total_count = graphene.Int(name="totalCount")
    page = graphene.Int()
    page_no = graphene.Int(name="pageNo")
    current_page = graphene.Int(name="currentPage")
    page_size = graphene.Int(name="pageSize")
    total_pages = graphene.Int(name="totalPages")
    has_next_page = graphene.Boolean(name="hasNextPage")
    has_prev_page = graphene.Boolean(name="hasPrevPage")
    has_more = graphene.Boolean(name="hasMore")


# ---------------------------------------------------------------------------
# Catálogo, Productos, Categorías y Tiendas
# ---------------------------------------------------------------------------


class DealType(graphene.ObjectType):
    id = graphene.ID()
    discount_type = graphene.String(name="discountType")
    discount_value = graphene.Float(name="discountValue")
    is_active = graphene.Boolean(name="isActive")


class NutritionType(graphene.ObjectType):
    name = graphene.String()
    quantity = graphene.String()


class AddonOptionType(graphene.ObjectType):
    id = graphene.ID()
    title = graphene.String()
    description = graphene.String()
    price = graphene.Float()
    is_selected = graphene.Boolean(name="isSelected")


class AddonType(graphene.ObjectType):
    id = graphene.ID()
    title = graphene.String()
    description = graphene.String()
    is_selected = graphene.Boolean(name="isSelected")
    quantity_minimum = graphene.Int(name="quantityMinimum")
    quantity_maximum = graphene.Int(name="quantityMaximum")
    options = graphene.List(AddonOptionType)


class ProductVariationType(graphene.ObjectType):
    id = graphene.ID()
    mongo_id = graphene.ID(name="_id")
    title = graphene.String()
    image = graphene.String()
    price = graphene.Float()
    actual_unit_price = graphene.Float(name="actualUnitPrice")
    discounted_unit_price = graphene.Float(name="discountedUnitPrice")
    discounted = graphene.Float()
    is_out_of_stock = graphene.Boolean(name="isOutOfStock")
    cart_quantity = graphene.Int(name="cartQuantity")
    is_selected = graphene.Boolean(name="isSelected")
    created_at = graphene.String(name="createdAt")
    updated_at = graphene.String(name="updatedAt")
    deal = graphene.Field(DealType)
    addons = graphene.List(AddonType)

    @staticmethod
    def resolve_mongo_id(parent, _info):
        if isinstance(parent, dict):
            return parent.get("id", parent.get("_id"))
        return getattr(parent, "id", None)

    @staticmethod
    def resolve_actual_unit_price(parent, _info):
        return getattr(parent, "price", None)

    @staticmethod
    def resolve_discounted_unit_price(parent, _info):
        deal = getattr(parent, "deal", None)
        if not deal or not deal.is_active:
            return None

        price = Decimal(str(parent.price))
        value = Decimal(str(deal.discount_value))
        if deal.discount_type == ProductDeal.DiscountType.PERCENTAGE:
            discounted = max(
                Decimal("0"),
                price * (Decimal("100") - value) / Decimal("100"),
            )
        else:
            discounted = max(Decimal("0"), price - value)
        return _amount(discounted)

    @staticmethod
    def resolve_is_selected(_parent, _info):
        return False

    @staticmethod
    def resolve_addons(_parent, _info):
        return []

    @staticmethod
    def resolve_deal(parent, _info):
        deal = getattr(parent, "deal", None)
        return deal if deal and deal.is_active else None


class ProductType(graphene.ObjectType):
    id = graphene.ID()
    mongo_id = graphene.ID(name="_id")
    title = graphene.String()
    description = graphene.String()
    image = graphene.String()
    category_id = graphene.ID(name="categoryId")
    is_popular = graphene.Boolean(name="isPopular")
    is_favourite = graphene.Boolean(name="isFavourite")
    is_out_of_stock = graphene.Boolean(name="isOutOfStock")
    cart_quantity = graphene.Int(name="cartQuantity")
    usage = graphene.String()
    ingredients = graphene.String()
    nutrition_detail = graphene.String(name="nutritionDetail")
    nutritions = graphene.List(NutritionType)
    variations = graphene.List(ProductVariationType)

    @staticmethod
    def resolve_mongo_id(parent, _info):
        return getattr(parent, "id", None)

    @staticmethod
    def resolve_is_popular(_parent, _info):
        return False

    @staticmethod
    def resolve_is_favourite(parent, _info):
        return bool(getattr(parent, "is_favourite", False))

    @staticmethod
    def resolve_nutritions(_parent, _info):
        return []

    @staticmethod
    def resolve_variations(parent, _info):
        prefetched = getattr(parent, "active_variations", None)
        if prefetched is not None:
            return prefetched
        return (
            parent.variations.filter(is_active=True)
            .select_related("deal")
            .order_by("sort_order", "id")
        )


class FavoriteFoodsResultType(graphene.ObjectType):
    success = graphene.Boolean()
    message = graphene.String()
    data = graphene.List(ProductType)


class ToggleFavoriteFoodResultType(graphene.ObjectType):
    success = graphene.Boolean()
    message = graphene.String()
    is_favorite = graphene.Boolean(name="isFavorite")


class ToggleFavoriteFoodSingleVendor(graphene.Mutation):
    class Arguments:
        id = graphene.ID(required=True)

    Output = ToggleFavoriteFoodResultType

    @staticmethod
    @transaction.atomic
    def mutate(_root, info, id):
        account = _single_vendor_customer(info)
        try:
            product_id = int(id)
        except (TypeError, ValueError) as error:
            raise GraphQLError(
                "Food ID must be an integer.",
                extensions={"code": "BAD_USER_INPUT"},
            ) from error

        product_exists = Product.objects.filter(
            pk=product_id,
            is_active=True,
            category__is_active=True,
            category__restaurant__isnull=True,
        ).exists()
        if not product_exists:
            raise GraphQLError(
                "Product not found.",
                extensions={"code": "NOT_FOUND"},
            )

        account = DemoAccount.objects.select_for_update().get(pk=account.pk)
        favorites = [str(value) for value in (account.favorite_products or [])]
        product_key = str(product_id)
        is_favorite = product_key not in favorites
        if is_favorite:
            favorites.append(product_key)
        else:
            favorites.remove(product_key)
        account.favorite_products = favorites
        account.save(update_fields=["favorite_products"])
        return ToggleFavoriteFoodResultType(
            success=True,
            message="Favorite updated",
            is_favorite=is_favorite,
        )


class SubCategoryType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    name = graphene.String()
    description = graphene.String()
    image = graphene.String()
    parent_id = graphene.ID(name="parentId")
    is_active = graphene.Boolean(name="isActive")


class CategoryPaginationType(graphene.ObjectType):
    total_items = graphene.Int(name="totalItems")
    has_more = graphene.Boolean(name="hasMore")


class CategoryType(graphene.ObjectType):
    id = graphene.ID()
    mongo_id = graphene.ID(name="_id")
    name = graphene.String()
    icon = graphene.String()
    image = graphene.String()
    description = graphene.String()
    item_count = graphene.Int(name="itemCount")
    view_type = graphene.String(name="viewType")
    pagination = graphene.Field(CategoryPaginationType)
    items = graphene.List(ProductType)

    @staticmethod
    def resolve_mongo_id(parent, _info):
        return getattr(parent, "id", None)

    @staticmethod
    def resolve_item_count(parent, _info):
        if hasattr(parent, "active_item_count"):
            return parent.active_item_count
        return parent.products.filter(is_active=True).count()

    @staticmethod
    def resolve_pagination(parent, _info):
        total_items = CategoryType.resolve_item_count(parent, _info)
        preview_limit = getattr(parent, "preview_limit", 10)
        return CategoryPaginationType(
            total_items=total_items,
            has_more=total_items > preview_limit,
        )

    @staticmethod
    def resolve_items(parent, _info):
        products = getattr(parent, "active_products", None)
        if products is None:
            products = list(
                parent.products.filter(is_active=True)
                .prefetch_related(
                    Prefetch(
                        "variations",
                        queryset=ProductVariation.objects.filter(
                            is_active=True
                        ).select_related("deal"),
                        to_attr="active_variations",
                    )
                )
                .order_by("sort_order", "title")
            )
        return products[: getattr(parent, "preview_limit", 10)]


class SingleVendorCategoryPaginationType(graphene.ObjectType):
    current_page = graphene.Int(name="currentPage")
    total_pages = graphene.Int(name="totalPages")
    total_items = graphene.Int(name="totalItems")
    has_more = graphene.Boolean(name="hasMore")


class SingleVendorCategoryItemsType(graphene.ObjectType):
    category_id = graphene.ID(name="categoryId")
    category_name = graphene.String(name="categoryName")
    items = graphene.List(ProductType)
    pagination = graphene.Field(SingleVendorCategoryPaginationType)


class BannerType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    title = graphene.String()
    description = graphene.String()
    action = graphene.String()
    screen = graphene.String()
    file = graphene.String()
    parameters = GenericScalar()
    button_text = graphene.String(name="buttonText")
    slug = graphene.String()
    shop_type = graphene.String(name="shopType")


class RestaurantLocationType(graphene.ObjectType):
    coordinates = graphene.List(graphene.Float)

    @staticmethod
    def resolve_coordinates(parent, _info):
        return parent.get("coordinates", [])


class OpeningTimeSlotType(graphene.ObjectType):
    start_time = graphene.List(graphene.String, name="startTime")
    end_time = graphene.List(graphene.String, name="endTime")

    @staticmethod
    def resolve_start_time(parent, _info):
        return parent.get("startTime", parent.get("start_time", []))

    @staticmethod
    def resolve_end_time(parent, _info):
        return parent.get("endTime", parent.get("end_time", []))


class OpeningTimeType(graphene.ObjectType):
    day = graphene.String()
    times = graphene.List(OpeningTimeSlotType)

    @staticmethod
    def resolve_day(parent, _info):
        return parent.get("day", "")

    @staticmethod
    def resolve_times(parent, _info):
        return parent.get("times", [])


class RestaurantCategoryPreviewType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    title = graphene.String()
    foods = graphene.List(ProductType)

    @staticmethod
    def resolve_title(parent, _info):
        return parent.name

    @staticmethod
    def resolve_foods(parent, _info):
        products = getattr(parent, "active_products", None)
        if products is None:
            products = _product_queryset().filter(category=parent)
        return products


class RestaurantPreviewType(graphene.ObjectType):
    class Meta:
        name = "RestaurantPreview"

    id = graphene.ID(name="_id")
    name = graphene.String()
    image = graphene.String()
    logo = graphene.String()
    slug = graphene.String()
    shop_type = graphene.String(name="shopType")
    minimum_order = graphene.Float(name="minimumOrder")
    delivery_time = graphene.Int(name="deliveryTime")
    location = graphene.Field(RestaurantLocationType)
    review_average = graphene.Float(name="reviewAverage")
    review_count = graphene.Int(name="reviewCount")
    categories = graphene.List(RestaurantCategoryPreviewType)
    cuisines = graphene.List(graphene.String)
    opening_times = graphene.List(OpeningTimeType, name="openingTimes")
    is_available = graphene.Boolean(name="isAvailable")
    is_active = graphene.Boolean(name="isActive")

    @staticmethod
    def resolve_location(parent, _info):
        return parent.location or {"coordinates": []}

    @staticmethod
    def resolve_cuisines(parent, _info):
        return list(parent.cuisines.order_by("name").values_list("name", flat=True))

    @staticmethod
    def resolve_categories(parent, _info):
        return parent.categories.filter(is_active=True).order_by(
            "sort_order", "name"
        ).prefetch_related(
            Prefetch(
                "products",
                queryset=_product_queryset(),
                to_attr="active_products",
            )
        )

    @staticmethod
    def resolve_opening_times(parent, _info):
        return parent.opening_times or []


class RestaurantCarouselPreviewType(RestaurantPreviewType):
    class Meta:
        name = "RestaurantCarouselPreview"


class RestaurantsPreviewType(graphene.ObjectType):
    restaurants = graphene.List(RestaurantPreviewType)


class CuisineType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    name = graphene.String()
    description = graphene.String()
    image = graphene.String()
    shop_type = graphene.String(name="shopType")


class ShopTypeData(graphene.ObjectType):
    id = graphene.ID(name="_id")
    image = graphene.String()
    name = graphene.String()
    slug = graphene.String()
    is_active = graphene.Boolean(name="isActive")


class ShopTypesResult(graphene.ObjectType):
    data = graphene.List(ShopTypeData)
    total = graphene.Int()
    total_count = graphene.Int(name="totalCount")
    page = graphene.Int()
    current_page = graphene.Int(name="currentPage")
    page_size = graphene.Int(name="pageSize")
    total_pages = graphene.Int(name="totalPages")
    has_next_page = graphene.Boolean(name="hasNextPage")
    has_prev_page = graphene.Boolean(name="hasPrevPage")


class ZoneLocationType(graphene.ObjectType):
    coordinates = GenericScalar()


class DeliveryZoneType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    title = graphene.String()
    description = graphene.String()
    location = graphene.Field(ZoneLocationType)
    is_active = graphene.Boolean(name="isActive")

    @staticmethod
    def resolve_location(parent, _info):
        return parent.location or {"coordinates": []}


class DealSectionType(graphene.ObjectType):
    items = graphene.List(ProductType)
    total_count = graphene.Int(name="totalCount")
    has_more = graphene.Boolean(name="hasMore")


class DealsType(graphene.ObjectType):
    limited_time = graphene.Field(DealSectionType, name="limitedTime")
    weekly = graphene.Field(DealSectionType)
    new_offers = graphene.Field(DealSectionType, name="newOffers")


class SingleVendorDiscoveryType(graphene.ObjectType):
    catalog_version = graphene.String(name="catalogVersion")
    banners = graphene.List(BannerType)
    categories = graphene.List(CategoryType)
    deals = graphene.Field(DealsType)


class CartAddonType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    addon_id = graphene.ID(name="addonId")
    option_id = graphene.ID(name="optionId")
    title = graphene.String()
    price = graphene.Float()


class CartDealInfoType(graphene.ObjectType):
    deal_id = graphene.ID(name="dealId")
    deal_title = graphene.String(name="dealTitle")
    discount_value = graphene.Float(name="discountValue")
    discount_type = graphene.String(name="discountType")


class CartVariationType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    variation_id = graphene.ID(name="variationId")
    variation_title = graphene.String(name="variationTitle")
    unit_price = graphene.Float(name="unitPrice")
    quantity = graphene.Int()
    addons = graphene.List(CartAddonType)
    addons_total = graphene.Float(name="addonsTotal")
    actual_unit_price = graphene.Float(name="actualUnitPrice")
    discounted_unit_price = graphene.Float(name="discountedUnitPrice")
    actual_item_total = graphene.Float(name="actualItemTotal")
    discounted_item_total = graphene.Float(name="discountedItemTotal")
    item_total = graphene.Float(name="itemTotal")
    deal_id = graphene.ID(name="dealId")
    deal_info = graphene.Field(CartDealInfoType, name="dealInfo")


class CartFoodType(graphene.ObjectType):
    category_id = graphene.ID(name="categoryId")
    food_id = graphene.ID(name="foodId")
    food_title = graphene.String(name="foodTitle")
    food_image = graphene.String(name="foodImage")
    variations = graphene.List(CartVariationType)
    actual_food_total = graphene.Float(name="actualFoodTotal")
    discounted_food_total = graphene.Float(name="discountedFoodTotal")
    food_total = graphene.Float(name="foodTotal")


class CartResultType(graphene.ObjectType):
    success = graphene.Boolean()
    message = graphene.String()
    actual_grand_total = graphene.Float(name="actualGrandTotal")
    discounted_grand_total = graphene.Float(name="discountedGrandTotal")
    total_discount = graphene.Float(name="totalDiscount")
    has_deals = graphene.Boolean(name="hasDeals")
    is_below_minimum_order = graphene.Boolean(name="isBelowMinimumOrder")
    low_order_fees = graphene.Float(name="lowOrderFees")
    max_order_amount = graphene.Float(name="maxOrderAmount")
    min_order_amount = graphene.Float(name="minOrderAmount")
    cart_id = graphene.ID(name="cartId")
    foods = graphene.List(CartFoodType)


class UpdateCartCountResultType(graphene.ObjectType):
    success = graphene.Boolean()
    message = graphene.String()
    quantity = graphene.Int()
    item_total = graphene.Float(name="itemTotal")
    food_total = graphene.Float(name="foodTotal")
    grand_total = graphene.Float(name="grandTotal")
    is_below_minimum_order = graphene.Boolean(name="isBelowMinimumOrder")


class CartMutationResultType(graphene.ObjectType):
    success = graphene.Boolean()
    message = graphene.String()


class CheckoutAddonType(graphene.ObjectType):
    id = graphene.ID()
    title = graphene.String()
    price = graphene.Float()
    addon_id = graphene.ID(name="addonId")


class CheckoutItemType(graphene.ObjectType):
    food_id = graphene.ID(name="foodId")
    food_title = graphene.String(name="foodTitle")
    category_id = graphene.ID(name="categoryId")
    variation_id = graphene.ID(name="variationId")
    variation_title = graphene.String(name="variationTitle")
    quantity = graphene.Int()
    unit_price = graphene.Float(name="unitPrice")
    addons = graphene.List(CheckoutAddonType)
    addons_total = graphene.Float(name="addonsTotal")
    item_total = graphene.Float(name="itemTotal")


class CheckoutDiscountDetailsType(graphene.ObjectType):
    deal_discount = graphene.Float(name="dealDiscount")


class CheckoutQuoteType(graphene.ObjectType):
    success = graphene.Boolean()
    message = graphene.String()
    cart_id = graphene.ID(name="cartId")
    subtotal = graphene.Float()
    delivery_charges = graphene.Float(name="deliveryCharges")
    original_delivery_charges = graphene.Float(name="originalDeliveryCharges")
    delivery_discount = graphene.Float(name="deliveryDiscount")
    service_fee = graphene.Float(name="serviceFee")
    minimum_order_fee = graphene.Float(name="minimumOrderFee")
    tax_amount = graphene.Float(name="taxAmount")
    tax_percentage = graphene.Float(name="taxPercentage")
    grand_total = graphene.Float(name="grandTotal")
    total_discount = graphene.Float(name="totalDiscount")
    discount_details = graphene.Field(
        CheckoutDiscountDetailsType, name="discountDetails"
    )
    has_active_subscription = graphene.Boolean(name="hasActiveSubscription")
    free_deliveries_remaining = graphene.Int(name="freeDeliveriesRemaining")
    minimum_order_amount = graphene.Float(name="minimumOrderAmount")
    is_below_minimum_order = graphene.Boolean(name="isBelowMinimumOrder")
    is_below_maximum_order = graphene.Boolean(name="isBelowMaximumOrder")
    coupon_discount_amount = graphene.Float(name="couponDiscountAmount")
    coupon_applied = graphene.Boolean(name="couponApplied")
    priority_delivery_fees = graphene.Float(name="priorityDeliveryFees")
    credits_used = graphene.Float(name="creditsUsed")
    maximum_order_amount = graphene.Float(name="maximumOrderAmount")
    checkout_quote_id = graphene.String(name="checkoutQuoteId")
    checkout_quote_expires_at = graphene.DateTime(name="checkoutQuoteExpiresAt")
    cart_revision = graphene.Int(name="cartRevision")
    items = graphene.List(CheckoutItemType)


class ScheduleTimeType(graphene.ObjectType):
    id = graphene.ID()
    start_time = graphene.String(name="startTime")
    end_time = graphene.String(name="endTime")
    max_order = graphene.Int(name="maxOrder")


class ScheduleTimingType(graphene.ObjectType):
    id = graphene.ID()
    times = graphene.List(ScheduleTimeType)


class ScheduleDayType(graphene.ObjectType):
    date = graphene.String()
    day = graphene.String()
    day_id = graphene.ID(name="dayId")
    timings = graphene.List(ScheduleTimingType)


class PublicConfigurationType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    currency = graphene.String()
    currency_symbol = graphene.String(name="currencySymbol")
    delivery_rate = graphene.Float(name="deliveryRate")
    twilio_enabled = graphene.Boolean(name="twilioEnabled")
    publishable_key = graphene.String(name="publishableKey")
    web_client_id = graphene.String(name="webClientID")
    web_amplitude_api_key = graphene.String(name="webAmplitudeApiKey")
    google_map_libraries = graphene.String(name="googleMapLibraries")
    google_color = graphene.String(name="googleColor")
    web_sentry_url = graphene.String(name="webSentryUrl")
    client_id = graphene.String(name="clientId")
    app_amplitude_api_key = graphene.String(name="appAmplitudeApiKey")
    customer_app_sentry_url = graphene.String(name="customerAppSentryUrl")
    firebase_key = graphene.String(name="firebaseKey")
    auth_domain = graphene.String(name="authDomain")
    project_id = graphene.String(name="projectId")
    storage_bucket = graphene.String(name="storageBucket")
    msg_sender_id = graphene.String(name="msgSenderId")
    app_id = graphene.String(name="appId")
    terms_and_conditions = graphene.String(name="termsAndConditions")
    privacy_policy = graphene.String(name="privacyPolicy")
    skip_mobile_verification = graphene.Boolean(name="skipMobileVerification")
    skip_email_verification = graphene.Boolean(name="skipEmailVerification")
    cost_type = graphene.String(name="costType")

    email = graphene.String()
    email_name = graphene.String(name="emailName")
    enable_email = graphene.Boolean(name="enableEmail")
    sandbox = graphene.Boolean()
    twilio_account_sid = graphene.String(name="twilioAccountSid")
    twilio_phone_number = graphene.String(name="twilioPhoneNumber")
    skip_whats_app_otp = graphene.Boolean(name="skipWhatsAppOTP")
    twilio_whats_app_number = graphene.String(name="twilioWhatsAppNumber")
    form_email = graphene.String(name="formEmail")
    send_grid_enabled = graphene.Boolean(name="sendGridEnabled")
    send_grid_email = graphene.String(name="sendGridEmail")
    send_grid_email_name = graphene.String(name="sendGridEmailName")
    dashboard_sentry_url = graphene.String(name="dashboardSentryUrl")
    api_sentry_url = graphene.String(name="apiSentryUrl")
    restaurant_app_sentry_url = graphene.String(name="restaurantAppSentryUrl")
    rider_app_sentry_url = graphene.String(name="riderAppSentryUrl")
    google_api_key = graphene.String(name="googleApiKey")
    cloudinary_upload_url = graphene.String(name="cloudinaryUploadUrl")
    android_client_id = graphene.String(name="androidClientID")
    ios_client_id = graphene.String(name="iOSClientID")
    expo_client_id = graphene.String(name="expoClientID")
    has_email_password_configured = graphene.Boolean(
        name="hasEmailPasswordConfigured"
    )
    has_paypal_secret_configured = graphene.Boolean(
        name="hasPaypalSecretConfigured"
    )
    has_stripe_secret_configured = graphene.Boolean(
        name="hasStripeSecretConfigured"
    )
    has_twilio_secret_configured = graphene.Boolean(
        name="hasTwilioSecretConfigured"
    )
    has_send_grid_secret_configured = graphene.Boolean(
        name="hasSendGridSecretConfigured"
    )
    measurement_id = graphene.String(name="measurementId")
    is_paid_version = graphene.Boolean(name="isPaidVersion")
    vapid_key = graphene.String(name="vapidKey")
    is_multi_vendor = graphene.Boolean(name="isMultiVendor")
    restaurant_count = graphene.Int(name="restaurantCount")
    is_app_launched = graphene.Boolean(name="isAppLaunched")

    @staticmethod
    def resolve_web_client_id(parent, _info):
        return settings.GOOGLE_CLIENT_ID or parent.web_client_id

    @staticmethod
    def resolve_vapid_key(parent, _info):
        return parent.firebase_vapid_key

    @staticmethod
    def resolve_is_multi_vendor(_parent, _info):
        return True

    @staticmethod
    def resolve_is_app_launched(_parent, _info):
        return True

    @staticmethod
    def resolve_restaurant_count(_parent, _info):
        return Restaurant.objects.filter(is_active=True).count()


def _product_queryset():
    return (
        Product.objects.filter(is_active=True)
        .order_by("sort_order", "title")
        .prefetch_related(
            Prefetch(
                "variations",
                queryset=ProductVariation.objects.filter(
                    is_active=True
                ).select_related("deal"),
                to_attr="active_variations",
            )
        )
    )


def _deal_section(section, limit):
    products = (
        Product.objects.filter(
            is_active=True,
            variations__is_active=True,
            variations__deal__is_active=True,
            variations__deal__section=section,
        )
        .distinct()
        .order_by("sort_order", "title")
        .prefetch_related(
            Prefetch(
                "variations",
                queryset=ProductVariation.objects.filter(
                    is_active=True
                ).select_related("deal"),
                to_attr="active_variations",
            )
        )
    )
    total_count = products.count()
    return DealSectionType(
        items=list(products[:limit]),
        total_count=total_count,
        has_more=total_count > limit,
    )


def _restaurants_for_shop(shop_type=None):
    restaurants = Restaurant.objects.filter(is_active=True).prefetch_related(
        "cuisines"
    )
    if shop_type:
        restaurants = restaurants.filter(shop_type__iexact=shop_type.strip())
    return restaurants


def _distance_km(restaurant, latitude, longitude):
    coordinates = (restaurant.location or {}).get("coordinates", [])
    if len(coordinates) != 2:
        return float("inf")
    try:
        restaurant_longitude, restaurant_latitude = map(float, coordinates)
    except (TypeError, ValueError):
        return float("inf")

    latitude_delta = radians(restaurant_latitude - latitude)
    longitude_delta = radians(restaurant_longitude - longitude)
    distance = (
        sin(latitude_delta / 2) ** 2
        + cos(radians(latitude))
        * cos(radians(restaurant_latitude))
        * sin(longitude_delta / 2) ** 2
    )
    return 6371 * 2 * asin(sqrt(distance))


def _restaurant_page(restaurants, page, limit):
    page = max(1, page or 1)
    limit = max(1, min(limit or 10, 50))
    start = (page - 1) * limit
    return restaurants[start : start + limit]


def _empty_pagination_meta(page=1, page_size=10):
    return PaginationMetaType(
        total=0,
        total_count=0,
        page=page,
        page_no=page,
        current_page=page,
        page_size=page_size,
        total_pages=0,
        has_next_page=False,
        has_prev_page=False,
        has_more=False,
    )


# ---------------------------------------------------------------------------
# Tipos de Pedidos, Usuarios, Finanzas, Reseñas y Soporte
# ---------------------------------------------------------------------------


class BusinessDetailsType(graphene.ObjectType):
    bank_name = graphene.String(name="bankName")
    account_name = graphene.String(name="accountName")
    account_number = graphene.String(name="accountNumber")
    account_code = graphene.String(name="accountCode")
    bussiness_reg_no = graphene.String(name="bussinessRegNo")
    company_reg_no = graphene.String(name="companyRegNo")
    tax_rate = graphene.Float(name="taxRate")


class OrderRestaurantStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    unique_restaurant_id = graphene.String(name="unique_restaurant_id")
    name = graphene.String()
    slug = graphene.String()
    image = graphene.String()
    logo = graphene.String()
    address = graphene.String()
    phone = graphene.String()
    city = graphene.String()
    post_code = graphene.String(name="postCode")
    username = graphene.String()
    order_prefix = graphene.String(name="orderPrefix")
    rating = graphene.Float()
    review_average = graphene.Float(name="reviewAverage")
    is_active = graphene.Boolean(name="isActive")
    is_available = graphene.Boolean(name="isAvailable")
    stripe_details_submitted = graphene.Boolean(name="stripeDetailsSubmitted")
    commission_rate = graphene.Float(name="commissionRate")
    bussiness_details = graphene.Field(
        BusinessDetailsType, name="bussinessDetails"
    )
    location = graphene.Field(RestaurantLocationType)


class WebNotificationType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    title = graphene.String()
    body = graphene.String()
    read = graphene.Boolean()
    navigate_to = graphene.String(name="navigateTo")
    created_at = graphene.String(name="createdAt")


class OrderAddonOptionStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    title = graphene.String()
    description = graphene.String()
    price = graphene.Float()
    is_active = graphene.Boolean(name="isActive")


class OrderAddonStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    title = graphene.String()
    description = graphene.String()
    quantity_minimum = graphene.Int(name="quantityMinimum")
    quantity_maximum = graphene.Int(name="quantityMaximum")
    is_active = graphene.Boolean(name="isActive")
    options = graphene.List(OrderAddonOptionStubType)


class OrderItemStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    food = graphene.ID()
    title = graphene.String()
    description = graphene.String()
    image = graphene.String()
    food_image = graphene.String(name="foodImage")
    food_title = graphene.String(name="foodTitle")
    variation_image = graphene.String(name="variationImage")
    variation_title = graphene.String(name="variationTitle")
    variation_total = graphene.Float(name="variationTotal")
    food_quantity = graphene.Int(name="foodQuantity")
    quantity = graphene.Int()
    variation = graphene.Field(ProductVariationType)
    addons = graphene.List(OrderAddonStubType)
    special_instructions = graphene.String(name="specialInstructions")
    is_active = graphene.Boolean(name="isActive")
    created_at = graphene.String(name="createdAt")
    updated_at = graphene.String(name="updatedAt")


class OrderDeliveryAddressStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    legacy_id = graphene.ID(name="id")
    location = graphene.Field(RestaurantLocationType)
    delivery_address = graphene.String(name="deliveryAddress")
    details = graphene.String()
    label = graphene.String()

    @staticmethod
    def resolve_location(parent, _info):
        if isinstance(parent, dict):
            location = parent.get("location")
            if location is not None:
                return location
            latitude = parent.get("latitude")
            longitude = parent.get("longitude")
            if latitude is None or longitude is None:
                return None
            return {"coordinates": [float(longitude), float(latitude)]}
        return {
            "coordinates": [
                float(parent.longitude),
                float(parent.latitude),
            ]
        }

    @staticmethod
    def resolve_legacy_id(parent, _info):
        return parent.get("id") if isinstance(parent, dict) else getattr(parent, "id", None)


class OrderUserStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    name = graphene.String()
    email = graphene.String()
    phone = graphene.String()


class OrderRiderStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    name = graphene.String()
    email = graphene.String()
    username = graphene.String()
    phone = graphene.String()
    image = graphene.String()
    available = graphene.Boolean()
    is_active = graphene.Boolean(name="isActive")
    zone = graphene.Field(DeliveryZoneType)
    location = graphene.Field(RestaurantLocationType)
    vehicle_type = graphene.String(name="vehicleType")
    assigned = graphene.Boolean()
    account_number = graphene.String(name="accountNumber")
    current_wallet_amount = graphene.Float(name="currentWalletAmount")
    total_wallet_amount = graphene.Float(name="totalWalletAmount")
    withdrawn_wallet_amount = graphene.Float(name="withdrawnWalletAmount")
    bussiness_details = graphene.Field(
        BusinessDetailsType, name="bussinessDetails"
    )
    created_at = graphene.String(name="createdAt")
    updated_at = graphene.String(name="updatedAt")


class OrderEtaCoordinateStubType(graphene.ObjectType):
    latitude = graphene.Float()
    longitude = graphene.Float()


class OrderRiderLocationStubType(graphene.ObjectType):
    latitude = graphene.Float()
    longitude = graphene.Float()
    accuracy = graphene.Float()
    heading = graphene.Float()
    speed = graphene.Float()
    recorded_at = graphene.String(name="recordedAt")


class OrderEtaStubType(graphene.ObjectType):
    time = graphene.String()
    distance = graphene.String()
    status = graphene.String()
    phase = graphene.String()
    source = graphene.String()
    ready_at = graphene.String(name="readyAt")
    base_arrival_at = graphene.String(name="baseArrivalAt")
    estimated_arrival_at = graphene.String(name="estimatedArrivalAt")
    window_start_at = graphene.String(name="windowStartAt")
    window_end_at = graphene.String(name="windowEndAt")
    duration_seconds = graphene.Int(name="durationSeconds")
    distance_meters = graphene.Float(name="distanceMeters")
    encoded_polyline = graphene.String(name="encodedPolyline")
    origin = graphene.Field(OrderEtaCoordinateStubType)
    destination = graphene.Field(OrderEtaCoordinateStubType)
    calculated_at = graphene.String(name="calculatedAt")
    last_location_at = graphene.String(name="lastLocationAt")
    version = graphene.Int()


class OrderStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    order_id = graphene.String(name="orderId")
    order_status = graphene.String(name="orderStatus")
    order_state = graphene.String(name="orderState")
    status = graphene.String()
    payment_method = graphene.String(name="paymentMethod")
    payment_status = graphene.String(name="paymentStatus")
    currency = graphene.String()
    exchange_rate_to_usd = graphene.Float(name="exchangeRateToUsd")
    order_amount = graphene.Float(name="orderAmount")
    paid_amount = graphene.Float(name="paidAmount")
    delivery_charges = graphene.Float(name="deliveryCharges")
    delivery_discount = graphene.Float(name="deliveryDiscount")
    coupon_discount = graphene.Float(name="couponDiscount")
    order_date = graphene.String(name="orderDate")
    expected_time = graphene.String(name="expectedTime")
    delivered_at = graphene.String(name="deliveredAt")
    tipping = graphene.Float()
    taxation_amount = graphene.Float(name="taxationAmount")
    created_at = graphene.String(name="createdAt")
    reason = graphene.String()
    is_picked_up = graphene.Boolean(name="isPickedUp")
    is_active = graphene.Boolean(name="isActive")
    is_priority = graphene.Boolean(name="isPriority")
    delivery_type = graphene.String(name="deliveryType")
    scheduled_at = graphene.String(name="scheduledAt")
    preparation_time = graphene.Int(name="preparationTime")
    completion_time = graphene.String(name="completionTime")
    eta = graphene.Field(OrderEtaStubType)
    accepted_at = graphene.String(name="acceptedAt")
    picked_at = graphene.String(name="pickedAt")
    delivered_at = graphene.String(name="deliveredAt")
    cancelled_at = graphene.String(name="cancelledAt")
    assigned_at = graphene.String(name="assignedAt")
    instructions = graphene.String()
    items_sub_total = graphene.Float(name="itemsSubTotal")
    minimum_order_fee = graphene.Float(name="minimumOrderFee")
    minimum_order_amount = graphene.Float(name="minimumOrderAmount")
    is_below_minimum_order = graphene.Boolean(name="isBelowMinimumOrder")
    is_below_maximum_order = graphene.Boolean(name="isBelowMaximumOrder")
    free_deliveries_remaining = graphene.Int(name="freeDeliveriesRemaining")
    priority_delivery_fees = graphene.Float(name="priorityDeliveryFees")
    deliver_charges_amount = graphene.Float(name="deliverChargesAmount")
    coupon_discount_applied = graphene.Boolean(name="couponDiscountApplied")
    credits_applied = graphene.Float(name="creditsApplied")
    restaurant = graphene.Field(OrderRestaurantStubType)
    delivery_address = graphene.Field(
        OrderDeliveryAddressStubType, name="deliveryAddress"
    )
    items = graphene.List(OrderItemStubType)
    user = graphene.Field(OrderUserStubType)
    rider = graphene.Field(OrderRiderStubType)


class RecentActiveOrderType(graphene.ObjectType):
    success = graphene.Boolean()
    message = graphene.String()
    raw_order = graphene.Field(OrderStubType, name="rawOrder")


class OrderDetailsPageType(graphene.ObjectType):
    success = graphene.Boolean()
    message = graphene.String()
    raw_order = graphene.Field(OrderStubType, name="rawOrder")
    data = graphene.Field(OrderStubType)


class OrderTrackingType(graphene.ObjectType):
    order_id = graphene.String(name="orderId")
    status = graphene.String()
    rider_location = graphene.Field(
        OrderRiderLocationStubType, name="riderLocation"
    )
    eta = graphene.Field(OrderEtaStubType)


class ActiveOrdersResultType(graphene.ObjectType):
    total_count = graphene.Int(name="totalCount")
    orders = graphene.List(OrderStubType)


class ReviewItemType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    rating = graphene.Float()
    description = graphene.String()
    comment = graphene.String()
    created_at = graphene.String(name="createdAt")
    user = graphene.Field(OrderUserStubType)
    order = graphene.Field(OrderStubType)


class ReviewsByRestaurantResultType(graphene.ObjectType):
    reviews = graphene.List(ReviewItemType)
    ratings = graphene.Float()
    total = graphene.Int()
    total_count = graphene.Int(name="totalCount")


class SupportTicketMessageType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    message = graphene.String()
    sender_type = graphene.String(name="senderType")
    created_at = graphene.String(name="createdAt")


class SupportTicketType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    ticket_id = graphene.String(name="ticketId")
    title = graphene.String()
    subject = graphene.String()
    description = graphene.String()
    category = graphene.String()
    order_id = graphene.String(name="orderId")
    other_details = graphene.String(name="otherDetails")
    status = graphene.String()
    priority = graphene.String()
    created_at = graphene.String(name="createdAt")
    updated_at = graphene.String(name="updatedAt")
    user = graphene.Field(OrderUserStubType)
    messages = graphene.List(SupportTicketMessageType)


class SingleUserSupportTicketsResultType(graphene.ObjectType):
    tickets = graphene.List(SupportTicketType)
    data = graphene.List(SupportTicketType)
    total_count = graphene.Int(name="totalCount")
    docs_count = graphene.Int(name="docsCount")
    current_page = graphene.Int(name="currentPage")
    total_pages = graphene.Int(name="totalPages")


class DashboardUsersType(graphene.ObjectType):
    users_count = graphene.Int(name="usersCount")
    vendors_count = graphene.Int(name="vendorsCount")
    restaurants_count = graphene.Int(name="restaurantsCount")
    riders_count = graphene.Int(name="ridersCount")


class DashboardPercentageChangeType(graphene.ObjectType):
    users_percent = graphene.Float(name="usersPercent")
    vendors_percent = graphene.Float(name="vendorsPercent")
    restaurants_percent = graphene.Float(name="restaurantsPercent")
    riders_percent = graphene.Float(name="ridersPercent")


class DashboardUsersByYearType(graphene.ObjectType):
    users_count = graphene.List(graphene.Int, name="usersCount")
    vendors_count = graphene.List(graphene.Int, name="vendorsCount")
    restaurants_count = graphene.List(graphene.Int, name="restaurantsCount")
    riders_count = graphene.List(graphene.Int, name="ridersCount")
    percentage_change = graphene.Field(
        DashboardPercentageChangeType, name="percentageChange"
    )


class DashboardOrdersByTypeResult(graphene.ObjectType):
    value = graphene.List(graphene.Float)
    label = graphene.List(graphene.String)


class DashboardSalesByTypeResult(graphene.ObjectType):
    value = graphene.List(graphene.Float)
    label = graphene.List(graphene.String)


class VendorStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    unique_id = graphene.String(name="unique_id")
    name = graphene.String()
    email = graphene.String()
    phone = graphene.String()
    image = graphene.String()
    user_type = graphene.String(name="userType")
    is_active = graphene.Boolean(name="isActive")
    created_at = graphene.String(name="createdAt")
    updated_at = graphene.String(name="updatedAt")
    restaurants = graphene.List(RestaurantPreviewType)


class AdminUserStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    name = graphene.String()
    email = graphene.String()
    phone = graphene.String()
    phone_is_verified = graphene.Boolean(name="phoneIsVerified")
    email_is_verified = graphene.Boolean(name="emailIsVerified")
    is_active = graphene.Boolean(name="isActive")
    status = graphene.String()
    last_login = graphene.String(name="lastLogin")
    notes = graphene.String()
    user_type = graphene.String(name="userType")
    created_at = graphene.String(name="createdAt")
    updated_at = graphene.String(name="updatedAt")
    notification_token = graphene.String(name="notificationToken")
    is_order_notification = graphene.Boolean(name="isOrderNotification")
    is_offer_notification = graphene.Boolean(name="isOfferNotification")
    favourite = GenericScalar()
    addresses = graphene.List(OrderDeliveryAddressStubType)

    @staticmethod
    def resolve_email(parent, _info):
        return parent.identifier

    @staticmethod
    def resolve_status(parent, _info):
        return "ACTIVE" if parent.is_active else "INACTIVE"

    @staticmethod
    def resolve_user_type(parent, _info):
        return parent.role

    @staticmethod
    def resolve_created_at(parent, _info):
        return parent.created_at.isoformat()

    @staticmethod
    def resolve_favourite(_parent, _info):
        return []

    @staticmethod
    def resolve_addresses(parent, _info):
        return parent.addresses.all()


class AdminStaffStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    name = graphene.String()
    email = graphene.String()
    phone = graphene.String()
    is_active = graphene.Boolean(name="isActive")
    user_type = graphene.String(name="userType")
    permissions = graphene.List(graphene.String)
    created_at = graphene.String(name="createdAt")
    updated_at = graphene.String(name="updatedAt")


class AdminRestaurantType(RestaurantPreviewType):
    unique_restaurant_id = graphene.String(name="unique_restaurant_id")
    address = graphene.String()
    username = graphene.String()
    order_prefix = graphene.String(name="orderPrefix")
    tax = graphene.Float()
    commission_rate = graphene.Float(name="commissionRate")
    shop_type = graphene.String(name="shopType")
    owner = graphene.Field(VendorStubType)
    zone = graphene.Field(DeliveryZoneType)


class RestaurantsPaginatedResult(graphene.ObjectType):
    data = graphene.List(AdminRestaurantType)
    total_count = graphene.Int(name="totalCount")
    current_page = graphene.Int(name="currentPage")
    total_pages = graphene.Int(name="totalPages")


class UsersPaginatedResult(graphene.ObjectType):
    data = graphene.List(AdminUserStubType)
    total_count = graphene.Int(name="totalCount")
    current_page = graphene.Int(name="currentPage")
    total_pages = graphene.Int(name="totalPages")


class CouponStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    title = graphene.String()
    discount = graphene.Float()
    coupon_type = graphene.String(name="couponType")
    enabled = graphene.Boolean()
    life_time_active = graphene.Boolean(name="lifeTimeActive")
    start_date = graphene.String(name="startDate")
    end_date = graphene.String(name="endDate")


class TipStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    tip_variations = graphene.List(graphene.Float, name="tipVariations")
    enabled = graphene.Boolean()


class AdminNotificationStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    title = graphene.String()
    body = graphene.String()
    recipient_type = graphene.String(name="recipientType")
    created_at = graphene.String(name="createdAt")


class UserDropDownItemType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    name = graphene.String()
    email = graphene.String()
    phone = graphene.String()


class CreditRecordStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    user = graphene.Field(OrderUserStubType)
    user_id = graphene.Field(OrderUserStubType, name="userId")
    order_id = graphene.String(name="orderId")
    record_type = graphene.String(name="recordType")
    amount = graphene.Float()
    reason = graphene.String()
    status = graphene.String()
    created_at = graphene.String(name="createdAt")
    updated_at = graphene.String(name="updatedAt")


class UserCreditsType(graphene.ObjectType):
    credits = graphene.Float()


class AuditLogStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    timestamp = graphene.String()
    admin = graphene.Field(OrderUserStubType)
    action = graphene.String()
    target_type = graphene.String(name="targetType")
    target_id = graphene.String(name="targetId")
    changes = GenericScalar()
    entity = graphene.String()
    entity_id = graphene.String(name="entityId")
    user = graphene.Field(OrderUserStubType)
    details = GenericScalar()
    created_at = graphene.String(name="createdAt")


class AuditLogsResultType(graphene.ObjectType):
    audit_logs = graphene.List(AuditLogStubType, name="auditLogs")
    total_count = graphene.Int(name="totalCount")
    current_page = graphene.Int(name="currentPage")
    total_pages = graphene.Int(name="totalPages")


class TransactionHistoryItemType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    transaction_id = graphene.String(name="transactionId")
    amount = graphene.Float()
    amount_currency = graphene.String(name="amountCurrency")
    amount_transferred = graphene.Float(name="amountTransferred")
    to_bank = graphene.Field(BusinessDetailsType, name="toBank")
    status = graphene.String()
    user_type = graphene.String(name="userType")
    user_id = graphene.String(name="userId")
    payment_method = graphene.String(name="paymentMethod")
    created_at = graphene.String(name="createdAt")
    user = graphene.Field(OrderUserStubType)
    restaurant = graphene.Field(OrderRestaurantStubType)
    store = graphene.Field(OrderRestaurantStubType)
    rider = graphene.Field(OrderRiderStubType)


class TransactionHistoryResultType(graphene.ObjectType):
    data = graphene.List(TransactionHistoryItemType)
    pagination = graphene.Field(PaginationMetaType)
    total_count = graphene.Int(name="totalCount")
    current_page = graphene.Int(name="currentPage")
    total_pages = graphene.Int(name="totalPages")


class WithdrawRequestItemType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    request_id = graphene.String(name="requestId")
    request_amount = graphene.Float(name="requestAmount")
    request_time = graphene.String(name="requestTime")
    created_at = graphene.String(name="createdAt")
    status = graphene.String()
    user = graphene.Field(OrderUserStubType)
    rider = graphene.Field(OrderRiderStubType)
    restaurant = graphene.Field(OrderRestaurantStubType)
    store = graphene.Field(OrderRestaurantStubType)


class WithdrawRequestsResultType(graphene.ObjectType):
    success = graphene.Boolean()
    message = graphene.String()
    data = graphene.List(WithdrawRequestItemType)
    pagination = graphene.Field(PaginationMetaType)
    total_count = graphene.Int(name="totalCount")
    current_page = graphene.Int(name="currentPage")
    total_pages = graphene.Int(name="totalPages")


class PlatformEarningDetailType(graphene.ObjectType):
    marketplace_commission = graphene.Float(name="marketplaceCommission")
    delivery_commission = graphene.Float(name="deliveryCommission")
    tax = graphene.Float()
    total_earnings = graphene.Float(name="totalEarnings")
    platform_fee = graphene.Float(name="platformFee")
    commission = graphene.Float()


class RiderEarningDetailType(graphene.ObjectType):
    rider_id = graphene.Field(OrderRiderStubType, name="riderId")
    total_earnings = graphene.Float(name="totalEarnings")
    rider_earnings = graphene.Float(name="riderEarnings")
    delivery_fee = graphene.Float(name="deliveryFee")
    tip = graphene.Float()


class StoreEarningDetailType(graphene.ObjectType):
    store_id = graphene.Field(OrderRestaurantStubType, name="storeId")
    total_earnings = graphene.Float(name="totalEarnings")
    store_earnings = graphene.Float(name="storeEarnings")
    order_amount = graphene.Float(name="orderAmount")


class GrandTotalEarningsType(graphene.ObjectType):
    platform_total = graphene.Float(name="platformTotal")
    rider_total = graphene.Float(name="riderTotal")
    store_total = graphene.Float(name="storeTotal")
    grand_total = graphene.Float(name="grandTotal")


class EarningBreakdownType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    order_id = graphene.String(name="orderId")
    order_type = graphene.String(name="orderType")
    payment_method = graphene.String(name="paymentMethod")
    created_at = graphene.String(name="createdAt")
    updated_at = graphene.String(name="updatedAt")
    platform_earnings = graphene.Field(
        PlatformEarningDetailType, name="platformEarnings"
    )
    rider_earnings = graphene.Field(
        RiderEarningDetailType, name="riderEarnings"
    )
    store_earnings = graphene.Field(
        StoreEarningDetailType, name="storeEarnings"
    )


class EarningItemType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    order_id = graphene.String(name="orderId")
    order_type = graphene.String(name="orderType")
    payment_method = graphene.String(name="paymentMethod")
    order_amount = graphene.Float(name="orderAmount")
    grand_total_earnings = graphene.Field(
        GrandTotalEarningsType, name="grandTotalEarnings"
    )
    earnings = graphene.Field(EarningBreakdownType)
    created_at = graphene.String(name="createdAt")


class EarningsResultType(graphene.ObjectType):
    success = graphene.Boolean()
    message = graphene.String()
    data = graphene.List(EarningItemType)
    pagination = graphene.Field(PaginationMetaType)
    total_count = graphene.Int(name="totalCount")
    current_page = graphene.Int(name="currentPage")
    total_pages = graphene.Int(name="totalPages")


class SubscriptionPlanItemType(graphene.ObjectType):
    id = graphene.ID()
    mongo_id = graphene.ID(name="_id")
    name = graphene.String()
    description = graphene.String()
    price = graphene.Float()
    amount = graphene.Float()
    interval = graphene.String()
    interval_count = graphene.Int(name="intervalCount")
    product_name = graphene.String(name="productName")
    product_id = graphene.String(name="productId")
    discount_percent = graphene.Float(name="discountPercent")
    duration = graphene.Int()
    is_active = graphene.Boolean(name="isActive")


class SubscriptionPlansResultType(graphene.ObjectType):
    plans = graphene.List(SubscriptionPlanItemType)


class TicketUserStubType(graphene.ObjectType):
    id = graphene.ID(name="_id")
    name = graphene.String()
    email = graphene.String()
    phone = graphene.String()
    user_type = graphene.String(name="userType")
    is_active = graphene.Boolean(name="isActive")
    unread_count = graphene.Int(name="unreadCount")
    last_message = graphene.String(name="lastMessage")
    updated_at = graphene.String(name="updatedAt")


class TicketUsersResultType(graphene.ObjectType):
    users = graphene.List(TicketUserStubType)
    data = graphene.List(TicketUserStubType)
    docs_count = graphene.Int(name="docsCount")
    total_count = graphene.Int(name="totalCount")
    current_page = graphene.Int(name="currentPage")
    total_pages = graphene.Int(name="totalPages")


# ---------------------------------------------------------------------------
# Root Query de Catálogo y Admin
# ---------------------------------------------------------------------------

def _require_admin(info):
    from accounts.schema import _account_from_request

    account = _account_from_request(info.context)
    if account is None:
        raise GraphQLError(
            "Authentication required",
            extensions={"code": "UNAUTHENTICATED"},
        )
    if account.role != DemoAccount.Role.ADMIN:
        raise GraphQLError(
            "Administrator access required",
            extensions={"code": "FORBIDDEN"},
        )
    return account


def _single_vendor_customer(info):
    from accounts.schema import _account_from_request

    account = _account_from_request(info.context)
    if not account or account.role != DemoAccount.Role.CUSTOMER:
        raise GraphQLError(
            "Customer authentication required",
            extensions={"code": "UNAUTHENTICATED"},
        )
    return account


def _cart_for_customer(account):
    cart, _ = SingleVendorCart.objects.get_or_create(customer=account)
    return cart


def _amount(value):
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _single_vendor_cart_data(account):
    cart = _cart_for_customer(account)
    grouped_foods = {}
    actual_total = Decimal("0.00")
    discounted_total = Decimal("0.00")
    has_deals = False

    for item in cart.items:
        try:
            product_id = int(item["productId"])
            variation_id = int(item["variationId"])
            quantity = int(item["quantity"])
        except (KeyError, TypeError, ValueError) as error:
            raise GraphQLError(
                "The saved cart contains an invalid item.",
                extensions={"code": "INVALID_CART"},
            ) from error
        if quantity < 1:
            raise GraphQLError(
                "Cart item quantities must be positive.",
                extensions={"code": "INVALID_CART"},
            )

        variation = (
            ProductVariation.objects.filter(
                pk=variation_id,
                product_id=product_id,
                is_active=True,
                product__is_active=True,
            )
            .select_related("product", "product__category")
            .first()
        )
        if variation is None or variation.is_out_of_stock or variation.product.is_out_of_stock:
            raise GraphQLError(
                "A cart item is no longer available.",
                extensions={"code": "ITEM_UNAVAILABLE"},
            )

        deal = getattr(variation, "deal", None)
        if deal and deal.is_active:
            has_deals = True
            if deal.discount_type == ProductDeal.DiscountType.PERCENTAGE:
                discount = variation.price * deal.discount_value / Decimal("100")
            else:
                discount = deal.discount_value
            discounted_unit_price = max(
                Decimal("0.00"), variation.price - discount
            )
        else:
            deal = None
            discounted_unit_price = variation.price

        actual_item_total = variation.price * quantity
        discounted_item_total = discounted_unit_price * quantity
        actual_total += actual_item_total
        discounted_total += discounted_item_total

        food = grouped_foods.setdefault(
            product_id,
            {
                "category_id": str(variation.product.category_id),
                "food_id": str(product_id),
                "food_title": variation.product.title,
                "food_image": variation.product.image,
                "variations": [],
                "actual_food_total": Decimal("0.00"),
                "discounted_food_total": Decimal("0.00"),
                "food_total": Decimal("0.00"),
            },
        )
        food["actual_food_total"] += actual_item_total
        food["discounted_food_total"] += discounted_item_total
        food["food_total"] += discounted_item_total
        food["variations"].append(
            {
                "id": f"{product_id}-{variation_id}",
                "variation_id": str(variation_id),
                "variation_title": variation.title,
                "unit_price": discounted_unit_price,
                "quantity": quantity,
                "addons": [],
                "addons_total": Decimal("0.00"),
                "actual_unit_price": variation.price,
                "discounted_unit_price": discounted_unit_price,
                "actual_item_total": actual_item_total,
                "discounted_item_total": discounted_item_total,
                "item_total": discounted_item_total,
                "deal_id": str(deal.pk) if deal else None,
                "deal_info": (
                    {
                        "deal_id": str(deal.pk),
                        "deal_title": deal.title,
                        "discount_value": deal.discount_value,
                        "discount_type": deal.discount_type,
                    }
                    if deal
                    else None
                ),
            }
        )

    return {
        "cart": cart,
        "foods": list(grouped_foods.values()),
        "actual_total": actual_total,
        "discounted_total": discounted_total,
        "has_deals": has_deals,
    }


def _cart_result(account, message="Cart loaded"):
    data = _single_vendor_cart_data(account)
    total_discount = data["actual_total"] - data["discounted_total"]
    return {
        "success": True,
        "message": message,
        "actual_grand_total": _amount(data["actual_total"]),
        "discounted_grand_total": _amount(data["discounted_total"]),
        "total_discount": _amount(total_discount),
        "has_deals": data["has_deals"],
        "is_below_minimum_order": False,
        "low_order_fees": 0,
        "max_order_amount": 0,
        "min_order_amount": 0,
        "cart_id": str(data["cart"].pk),
        "foods": data["foods"],
    }


def _replace_cart_item(account, product_id, variation_id, quantity):
    try:
        product_id = int(product_id)
        variation_id = int(variation_id)
        quantity = int(quantity)
    except (TypeError, ValueError) as error:
        raise GraphQLError(
            "Product, variation, and quantity must be valid.",
            extensions={"code": "BAD_USER_INPUT"},
        ) from error
    if quantity < 0 or quantity > 99:
        raise GraphQLError(
            "Cart quantity must be between 0 and 99.",
            extensions={"code": "BAD_USER_INPUT"},
        )
    product = Product.objects.filter(pk=product_id, is_active=True).first()
    variation = ProductVariation.objects.filter(
        pk=variation_id,
        product_id=product_id,
        is_active=True,
    ).first()
    if (
        product is None
        or variation is None
        or product.is_out_of_stock
        or variation.is_out_of_stock
    ):
        raise GraphQLError(
            "The selected product variation is unavailable.",
            extensions={"code": "ITEM_UNAVAILABLE"},
        )

    cart = _cart_for_customer(account)
    items = [
        item
        for item in cart.items
        if not (
            str(item.get("productId")) == str(product_id)
            and str(item.get("variationId")) == str(variation_id)
        )
    ]
    if quantity:
        items.append(
            {
                "productId": str(product_id),
                "variationId": str(variation_id),
                "quantity": quantity,
            }
        )
    cart.items = items
    cart.revision += 1
    cart.save(update_fields=["items", "revision", "updated_at"])
    return cart


def _checkout_data(account, is_pickup=False):
    cart_data = _single_vendor_cart_data(account)
    subtotal = cart_data["discounted_total"]
    configuration = StoreConfiguration.objects.filter(pk=1).first()
    delivery_charges = (
        Decimal("0.00")
        if is_pickup or configuration is None
        else configuration.delivery_rate
    )
    grand_total = subtotal + delivery_charges
    expires_at = timezone.now() + timedelta(minutes=10)
    quote_id = signing.dumps(
        {
            "customer": str(account.pk),
            "cartRevision": cart_data["cart"].revision,
            "isPickup": bool(is_pickup),
            "subtotal": str(subtotal),
            "deliveryCharges": str(delivery_charges),
        },
        salt="enatega.single-vendor.checkout",
    )
    items = [
        {
            "food_id": food["food_id"],
            "food_title": food["food_title"],
            "category_id": food["category_id"],
            "variation_id": variation["variation_id"],
            "variation_title": variation["variation_title"],
            "quantity": variation["quantity"],
            "unit_price": _amount(variation["discounted_unit_price"]),
            "addons": [],
            "addons_total": 0,
            "item_total": _amount(variation["discounted_item_total"]),
        }
        for food in cart_data["foods"]
        for variation in food["variations"]
    ]
    return {
        "success": True,
        "message": "Checkout calculated",
        "cart_id": str(cart_data["cart"].pk),
        "subtotal": _amount(subtotal),
        "delivery_charges": _amount(delivery_charges),
        "original_delivery_charges": _amount(delivery_charges),
        "delivery_discount": 0,
        "service_fee": 0,
        "minimum_order_fee": 0,
        "tax_amount": 0,
        "tax_percentage": 0,
        "grand_total": _amount(grand_total),
        "total_discount": _amount(
            cart_data["actual_total"] - cart_data["discounted_total"]
        ),
        "discount_details": {
            "deal_discount": _amount(
                cart_data["actual_total"] - cart_data["discounted_total"]
            )
        },
        "has_active_subscription": False,
        "free_deliveries_remaining": 0,
        "minimum_order_amount": 0,
        "is_below_minimum_order": False,
        "is_below_maximum_order": False,
        "coupon_discount_amount": 0,
        "coupon_applied": False,
        "priority_delivery_fees": 0,
        "credits_used": 0,
        "maximum_order_amount": 0,
        "checkout_quote_id": quote_id,
        "checkout_quote_expires_at": expires_at,
        "cart_revision": cart_data["cart"].revision,
        "items": items,
    }


def _order_payload(order):
    address = order.address or {}
    try:
        coordinates = [
            float(address["longitude"]),
            float(address["latitude"]),
        ]
    except (KeyError, TypeError, ValueError):
        coordinates = None

    items = []
    for index, item in enumerate(order.items or []):
        price = Decimal(str(item.get("price", item.get("unitPrice", "0"))))
        quantity = int(item.get("quantity", 0))
        variation_id = item.get("variationId") or item.get("variation_id")
        food_id = item.get("foodId") or item.get("food_id") or item.get("food")
        title = item.get("title") or item.get("foodTitle") or ""
        variation_title = item.get("variationTitle") or item.get("variation_title") or ""
        items.append(
            {
                "id": f"{order.pk}-{index}",
                "food": str(food_id) if food_id is not None else None,
                "title": title,
                "food_title": title,
                "description": item.get("description", ""),
                "image": item.get("image", ""),
                "food_image": item.get("image", ""),
                "variation_title": variation_title,
                "variation_image": item.get("variationImage", ""),
                "variation_total": float(price * quantity),
                "food_quantity": quantity,
                "quantity": quantity,
                "variation": {
                    "id": str(variation_id) if variation_id is not None else None,
                    "title": variation_title,
                    "price": float(price),
                    "discounted": float(price),
                },
                "addons": [],
                "is_active": True,
                "created_at": order.created_at.isoformat(),
                "updated_at": order.created_at.isoformat(),
            }
        )

    restaurant = {
        "name": "Enatega",
        "image": "",
        "address": "",
        "location": {"coordinates": []},
    }
    expected_time = None
    rider_payload = None
    if isinstance(order, MultiVendorOrder):
        business_restaurant = order.business.restaurant
        if business_restaurant:
            restaurant = {
                "id": str(business_restaurant.pk),
                "name": business_restaurant.name,
                "slug": business_restaurant.slug,
                "image": business_restaurant.image,
                "logo": business_restaurant.logo,
                "address": business_restaurant.address,
                "location": business_restaurant.location,
            }
            expected_time = (
                order.created_at
                + timedelta(minutes=business_restaurant.delivery_time)
            ).isoformat()
    if order.assigned_rider_id:
        rider_profile = order.assigned_rider
        rider = rider_profile.account
        rider_payload = {
            "id": str(rider.pk),
            "name": rider.name,
            "email": rider.identifier,
            "phone": rider.phone,
            "is_active": rider.is_active,
            "vehicle_type": rider_profile.vehicle_type,
            "available": rider_profile.is_available,
            "location": {
                "coordinates": [
                    float(rider_profile.longitude),
                    float(rider_profile.latitude),
                ]
            }
            if (
                rider_profile.latitude is not None
                and rider_profile.longitude is not None
            )
            else None,
        }

    return {
        "id": str(order.pk),
        "order_id": order.order_id,
        "order_status": order.status,
        "order_state": order.status,
        "status": order.status,
        "payment_method": order.payment_method,
        "payment_status": order.payment_status,
        "currency": order.currency,
        "exchange_rate_to_usd": (
            float(order.exchange_rate_to_usd)
            if order.exchange_rate_to_usd is not None
            else None
        ),
        "order_amount": float(order.order_amount),
        "paid_amount": 0,
        "delivery_charges": float(order.delivery_charges),
        "delivery_discount": 0,
        "coupon_discount": 0,
        "tipping": float(order.tipping),
        "taxation_amount": float(order.taxation_amount),
        "created_at": order.created_at.isoformat(),
        "order_date": order.order_date.isoformat(),
        "expected_time": expected_time,
        "is_picked_up": order.is_picked_up,
        "is_priority": False,
        "delivery_type": "PICKUP" if order.is_picked_up else "DELIVERY",
        "instructions": order.instructions,
        "items_sub_total": float(order.order_amount - order.delivery_charges - order.tipping),
        "restaurant": restaurant,
        "delivery_address": {
            "id": address.get("id"),
            "delivery_address": address.get("deliveryAddress", ""),
            "details": address.get("details", ""),
            "label": address.get("label", ""),
            "latitude": address.get("latitude"),
            "longitude": address.get("longitude"),
            "location": {"coordinates": coordinates} if coordinates else None,
        },
        "rider": rider_payload,
        "items": items,
    }


_ACTIVE_ORDER_STATUSES = {
    "PENDING",
    "CONFIRMED",
    "PREPARING",
    "READY_FOR_PICKUP",
    "OUT_FOR_DELIVERY",
    "ACCEPTED",
    "ASSIGNED",
    "PICKED",
}


class UpdateSingleVendorCart(graphene.Mutation):
    class Arguments:
        input = CartInput(required=True)

    Output = CartResultType

    @staticmethod
    @transaction.atomic
    def mutate(_root, info, input):
        account = _single_vendor_customer(info)
        for food in input.food:
            variation = food.variation
            if variation.addons:
                raise GraphQLError(
                    "Product add-ons are not configured for this store.",
                    extensions={"code": "UNSUPPORTED_OPTION"},
                )
            _replace_cart_item(
                account,
                food.id,
                variation.id,
                variation.count,
            )
        return _cart_result(account, "Cart updated")


class UpdateSingleVendorCartCount(graphene.Mutation):
    class Arguments:
        input = UpdateCartCountInput(required=True)

    Output = UpdateCartCountResultType

    @staticmethod
    @transaction.atomic
    def mutate(_root, info, input):
        account = _single_vendor_customer(info)
        expected_line_id = f"{input.food_id}-{input.variation}"
        if input.variation_id != expected_line_id:
            raise GraphQLError(
                "The cart item changed. Refresh your cart and try again.",
                extensions={"code": "STALE_CART_ITEM"},
            )
        if input.action not in {"increase", "decrease", "delete"}:
            raise GraphQLError(
                "Cart action is invalid.",
                extensions={"code": "BAD_USER_INPUT"},
            )
        cart = _cart_for_customer(account)
        current_item = next(
            (
                item
                for item in cart.items
                if str(item.get("productId")) == str(input.food_id)
                and str(item.get("variationId")) == str(input.variation)
            ),
            None,
        )
        if current_item is None:
            raise GraphQLError(
                "The cart item changed. Refresh your cart and try again.",
                extensions={"code": "STALE_CART_ITEM"},
            )
        current_quantity = int(current_item["quantity"])
        if (
            (input.action == "delete" and input.count != 0)
            or (input.action == "increase" and input.count <= current_quantity)
            or (
                input.action == "decrease"
                and not 0 <= input.count <= current_quantity
            )
        ):
            raise GraphQLError(
                "Cart action does not match the requested quantity.",
                extensions={"code": "BAD_USER_INPUT"},
            )
        cart = _replace_cart_item(
            account,
            input.food_id,
            input.variation,
            input.count,
        )
        data = _single_vendor_cart_data(account)
        food = next(
            (
                item
                for item in data["foods"]
                if item["food_id"] == str(input.food_id)
            ),
            None,
        )
        variation = next(
            (
                item
                for item in food["variations"]
                if item["variation_id"] == str(input.variation)
            ),
            None,
        ) if food else None
        line_total = (
            variation["discounted_item_total"]
            if variation
            else Decimal("0.00")
        )
        return {
            "success": True,
            "message": "Cart updated",
            "quantity": input.count,
            "item_total": _amount(line_total),
            "food_total": _amount(
                food["discounted_food_total"] if food else Decimal("0.00")
            ),
            "grand_total": _amount(data["discounted_total"]),
            "is_below_minimum_order": False,
        }


class ClearSingleVendorCart(graphene.Mutation):
    class Arguments:
        pass

    Output = CartMutationResultType

    @staticmethod
    @transaction.atomic
    def mutate(_root, info):
        account = _single_vendor_customer(info)
        cart = _cart_for_customer(account)
        cart.items = []
        cart.revision += 1
        cart.save(update_fields=["items", "revision", "updated_at"])
        return {"success": True, "message": "Cart cleared"}


class CatalogQuery(graphene.ObjectType):
    single_vendor_discovery = graphene.Field(
        SingleVendorDiscoveryType,
        preview_limit=graphene.Int(name="previewLimit"),
        deal_limit=graphene.Int(name="dealLimit"),
    )
    get_category_items_single_vendor = graphene.Field(
        SingleVendorCategoryItemsType,
        category_id=graphene.ID(required=True, name="categoryId"),
        skip=graphene.Int(default_value=0),
        limit=graphene.Int(default_value=24),
        search=graphene.String(),
    )
    get_food_details = graphene.Field(
        ProductType,
        food_id=graphene.ID(required=True, name="foodId"),
        category_id=graphene.ID(name="categoryId"),
    )
    get_similar_foods = graphene.Field(
        SingleVendorCategoryItemsType,
        food_id=graphene.ID(required=True, name="foodId"),
        skip=graphene.Int(default_value=0),
        limit=graphene.Int(default_value=5),
    )
    get_favorite_foods_single_vendor = graphene.Field(
        FavoriteFoodsResultType,
        limit=graphene.Int(default_value=50),
        skip=graphene.Int(default_value=0),
    )
    fetch_category_details_by_store_id = graphene.List(
        CategoryType,
        store_id=graphene.ID(name="storeId"),
        restaurant_id=graphene.ID(name="restaurantId"),
    )
    popular_items = graphene.List(
        ProductType,
        restaurant_id=graphene.ID(name="restaurantId"),
        store_id=graphene.ID(name="storeId"),
        limit=graphene.Int(),
    )
    sub_categories = graphene.List(
        SubCategoryType,
        category_id=graphene.ID(name="categoryId"),
        restaurant_id=graphene.ID(name="restaurantId"),
        store_id=graphene.ID(name="storeId"),
    )
    public_configuration = graphene.Field(PublicConfigurationType)
    configuration = graphene.Field(PublicConfigurationType)
    admin_configuration = graphene.Field(PublicConfigurationType)
    web_notifications = graphene.List(WebNotificationType)
    notifications = graphene.List(AdminNotificationStubType)
    orders = graphene.List(
        OrderStubType,
        user_id=graphene.ID(name="userId"),
        restaurant_id=graphene.ID(name="restaurantId"),
        status=graphene.String(),
        limit=graphene.Int(),
        offset=graphene.Int(),
    )
    get_users_past_orders = graphene.List(
        OrderStubType,
        user_id=graphene.ID(name="userId"),
        limit=graphene.Int(),
        offset=graphene.Int(),
        page=graphene.Int(),
    )
    get_users_active_orders = graphene.List(
        OrderStubType,
        user_id=graphene.ID(name="userId"),
        limit=graphene.Int(),
        page=graphene.Int(),
    )
    get_user_cart = graphene.Field(CartResultType)
    calculate_checkout = graphene.Field(
        CheckoutQuoteType,
        is_pickup=graphene.Boolean(name="isPickup"),
        lat_destination=graphene.Float(name="latDestination"),
        long_destination=graphene.Float(name="longDestination"),
        coupon=graphene.String(),
    )
    get_schedule_by_day = graphene.List(ScheduleDayType)
    recent_active_order = graphene.Field(RecentActiveOrderType)
    order_details_page = graphene.Field(
        OrderDetailsPageType,
        order_id=graphene.String(required=True, name="orderId"),
    )
    order_tracking = graphene.Field(
        OrderTrackingType,
        id=graphene.ID(required=True),
    )
    all_orders_without_pagination = graphene.List(
        OrderStubType,
        date_keyword=graphene.String(name="dateKeyword"),
        starting_date=graphene.String(name="starting_date"),
        ending_date=graphene.String(name="ending_date"),
        order_status=graphene.List(graphene.String, name="orderStatus"),
        search=graphene.String(),
    )
    banners = graphene.List(BannerType)
    cuisines = graphene.List(CuisineType)
    attached_cuisines = graphene.List(CuisineType)
    near_by_restaurants_cuisines = graphene.List(
        CuisineType,
        latitude=graphene.Float(),
        longitude=graphene.Float(),
        shop_type=graphene.String(name="shopType"),
    )
    near_by_restaurants_preview = graphene.Field(
        RestaurantsPreviewType,
        latitude=graphene.Float(),
        longitude=graphene.Float(),
        page=graphene.Int(),
        limit=graphene.Int(),
        shop_type=graphene.String(name="shopType"),
    )
    most_ordered_restaurants_preview = graphene.List(
        RestaurantCarouselPreviewType,
        latitude=graphene.Float(),
        longitude=graphene.Float(),
        page=graphene.Int(),
        limit=graphene.Int(),
        shop_type=graphene.String(name="shopType"),
    )
    top_rated_vendors_preview = graphene.List(
        RestaurantCarouselPreviewType,
        latitude=graphene.Float(),
        longitude=graphene.Float(),
    )
    recent_order_restaurants_preview = graphene.List(
        RestaurantCarouselPreviewType,
        latitude=graphene.Float(),
        longitude=graphene.Float(),
    )
    fetch_all_shop_types = graphene.Field(ShopTypesResult)
    fetch_shop_types = graphene.Field(
        ShopTypesResult,
        filter=graphene.Argument(FetchShopTypeFilter),
        pagination=graphene.Argument(PaginationInput),
    )
    zones = graphene.List(DeliveryZoneType)
    riders = graphene.List(OrderRiderStubType)
    staffs = graphene.List(AdminStaffStubType)
    get_active_orders = graphene.Field(
        ActiveOrdersResultType,
        restaurant_id=graphene.ID(name="restaurantId"),
        page=graphene.Int(),
        rows_per_page=graphene.Int(name="rowsPerPage"),
        order_status=graphene.List(graphene.String, name="orderStatus"),
        actions=graphene.List(graphene.String),
        search=graphene.String(),
    )
    get_dashboard_users = graphene.Field(DashboardUsersType)
    get_dashboard_users_by_year = graphene.Field(
        DashboardUsersByYearType,
        year=graphene.Int(),
    )
    get_dashboard_orders_by_type = graphene.Field(DashboardOrdersByTypeResult)
    get_dashboard_sales_by_type = graphene.Field(DashboardSalesByTypeResult)
    vendors = graphene.List(VendorStubType)
    users = graphene.List(AdminUserStubType)
    user = graphene.Field(AdminUserStubType, id=graphene.ID(required=True))
    users_paginated = graphene.Field(
        UsersPaginatedResult,
        page=graphene.Int(),
        limit=graphene.Int(),
        search=graphene.String(),
        registration_method=graphene.String(name="registrationMethod"),
        status=graphene.String(),
    )
    restaurant = graphene.Field(
        AdminRestaurantType,
        id=graphene.ID(),
        slug=graphene.String(),
    )
    restaurants = graphene.List(AdminRestaurantType)
    restaurants_paginated = graphene.Field(
        RestaurantsPaginatedResult,
        page=graphene.Int(),
        rows_per_page=graphene.Int(name="rowsPerPage"),
        limit=graphene.Int(),
        search=graphene.String(),
        shop_type=graphene.String(name="shopType"),
    )
    reviews_by_restaurant = graphene.Field(
        ReviewsByRestaurantResultType,
        restaurant=graphene.String(),
        restaurant_id=graphene.ID(name="restaurantId"),
        slug=graphene.String(),
    )
    coupons = graphene.List(CouponStubType)
    coupons_by_restaurant = graphene.List(
        CouponStubType,
        name="couponsbyRestaurant",
    )
    get_all_user_credits = graphene.Field(UserCreditsType)
    tips = graphene.Field(TipStubType)
    get_all_users_drop_down_search = graphene.List(
        UserDropDownItemType,
        search=graphene.String(),
        search_term=graphene.String(name="searchTerm"),
    )
    get_all_credits_records = graphene.List(
        CreditRecordStubType,
        search=graphene.String(),
        search_term=graphene.String(name="searchTerm"),
        page=graphene.Int(),
        limit=graphene.Int(),
    )
    audit_logs = graphene.Field(
        AuditLogsResultType,
        search=graphene.String(),
        page=graphene.Int(),
        limit=graphene.Int(),
    )
    transaction_history = graphene.Field(
        TransactionHistoryResultType,
        user_type=graphene.Argument(UserTypeEnum, name="userType"),
        user_id=graphene.String(name="userId"),
        search=graphene.String(),
        page=graphene.Int(),
        limit=graphene.Int(),
        pagination=graphene.Argument(PaginationInput),
        date_filter=graphene.Argument(DateFilterInput, name="dateFilter"),
        starting_date=graphene.String(name="startingDate"),
        ending_date=graphene.String(name="endingDate"),
    )
    withdraw_requests = graphene.Field(
        WithdrawRequestsResultType,
        user_type=graphene.Argument(UserTypeEnum, name="userType"),
        user_id=graphene.String(name="userId"),
        search=graphene.String(),
        page=graphene.Int(),
        limit=graphene.Int(),
        pagination=graphene.Argument(PaginationInput),
    )
    earnings = graphene.Field(
        EarningsResultType,
        user_type=graphene.Argument(UserTypeEnum, name="userType"),
        user_id=graphene.String(name="userId"),
        order_type=graphene.Argument(OrderTypeEnum, name="orderType"),
        payment_method=graphene.Argument(
            PaymentMethodEnum, name="paymentMethod"
        ),
        search=graphene.String(),
        page=graphene.Int(),
        limit=graphene.Int(),
        pagination=graphene.Argument(PaginationInput),
        date_filter=graphene.Argument(DateFilterInput, name="dateFilter"),
        starting_date=graphene.String(name="startingDate"),
        ending_date=graphene.String(name="endingDate"),
    )
    get_all_subscription_plans = graphene.Field(SubscriptionPlansResultType)
    get_ticket_users = graphene.Field(
        TicketUsersResultType,
        input=graphene.Argument(FiltersInput),
        filters=graphene.Argument(FiltersInput),
        page=graphene.Int(),
        limit=graphene.Int(),
    )
    get_single_user_support_tickets = graphene.Field(
        SingleUserSupportTicketsResultType,
        input=graphene.Argument(SingleUserSupportTicketsInput),
        user_id=graphene.ID(name="userId"),
        page=graphene.Int(),
        limit=graphene.Int(),
    )

    @staticmethod
    def resolve_single_vendor_discovery(
        _root, _info, preview_limit=10, deal_limit=20
    ):
        preview_limit = max(0, min(preview_limit or 10, 50))
        deal_limit = max(0, min(deal_limit or 20, 50))

        categories = (
            Category.objects.filter(is_active=True, restaurant__isnull=True)
            .annotate(
                active_item_count=Count(
                    "products", filter=Q(products__is_active=True)
                )
            )
            .order_by("sort_order", "name")
            .prefetch_related(
                Prefetch(
                    "products",
                    queryset=_product_queryset(),
                    to_attr="active_products",
                )
            )
        )
        for category in categories:
            category.preview_limit = preview_limit

        configuration = StoreConfiguration.objects.filter(pk=1).first()
        if configuration is None:
            configuration = StoreConfiguration()

        return SingleVendorDiscoveryType(
            catalog_version=configuration.catalog_version,
            banners=Banner.objects.filter(is_active=True),
            categories=categories,
            deals=DealsType(
                limited_time=_deal_section(
                    ProductDeal.Section.LIMITED_TIME, deal_limit
                ),
                weekly=_deal_section(ProductDeal.Section.WEEKLY, deal_limit),
                new_offers=_deal_section(
                    ProductDeal.Section.NEW_OFFERS, deal_limit
                ),
            ),
        )

    @staticmethod
    def resolve_get_category_items_single_vendor(
        _root, _info, category_id, skip=0, limit=24, search=None
    ):
        try:
            category_pk = int(category_id)
        except (TypeError, ValueError) as error:
            raise GraphQLError(
                "Category ID must be an integer.",
                extensions={"code": "BAD_USER_INPUT"},
            ) from error

        category = Category.objects.filter(
            pk=category_pk,
            is_active=True,
            restaurant__isnull=True,
        ).first()
        if category is None:
            return None

        limit = max(1, min(limit or 24, 50))
        offset = max(skip or 0, 0)
        products = category.products.filter(is_active=True)
        if search and search.strip():
            products = products.filter(
                Q(title__icontains=search.strip())
                | Q(description__icontains=search.strip())
            )

        total_items = products.count()
        items = list(
            products.order_by("sort_order", "title")
            .prefetch_related(
                Prefetch(
                    "variations",
                    queryset=ProductVariation.objects.filter(
                        is_active=True
                    ).select_related("deal"),
                    to_attr="active_variations",
                )
            )[offset : offset + limit]
        )
        total_pages = (total_items + limit - 1) // limit

        return SingleVendorCategoryItemsType(
            category_id=str(category.pk),
            category_name=category.name,
            items=items,
            pagination=SingleVendorCategoryPaginationType(
                current_page=offset // limit + 1,
                total_pages=total_pages,
                total_items=total_items,
                has_more=offset + len(items) < total_items,
            ),
        )

    @staticmethod
    def resolve_get_food_details(_root, _info, food_id, category_id=None):
        try:
            product_id = int(food_id)
        except (TypeError, ValueError) as error:
            raise GraphQLError(
                "Food ID must be an integer.",
                extensions={"code": "BAD_USER_INPUT"},
            ) from error

        product = _product_queryset().filter(
            pk=product_id,
            category__is_active=True,
            category__restaurant__isnull=True,
        ).first()
        if product is None or (
            category_id is not None and str(product.category_id) != str(category_id)
        ):
            return None
        return product

    @staticmethod
    def resolve_get_similar_foods(_root, _info, food_id, skip=0, limit=5):
        try:
            product_id = int(food_id)
        except (TypeError, ValueError) as error:
            raise GraphQLError(
                "Food ID must be an integer.",
                extensions={"code": "BAD_USER_INPUT"},
            ) from error

        product = Product.objects.filter(
            pk=product_id,
            is_active=True,
            category__is_active=True,
            category__restaurant__isnull=True,
        ).first()
        if product is None:
            return None

        limit = max(1, min(limit or 5, 50))
        offset = max(skip or 0, 0)
        products = Product.objects.filter(
            is_active=True,
            category_id=product.category_id,
            category__is_active=True,
            category__restaurant__isnull=True,
        ).exclude(pk=product.pk)
        total_items = products.count()
        items = list(
            _product_queryset()
            .filter(pk__in=products.values("pk"))
            .order_by("sort_order", "title")[offset : offset + limit]
        )
        return SingleVendorCategoryItemsType(
            category_id=str(product.category_id),
            category_name=product.category.name,
            items=items,
            pagination=SingleVendorCategoryPaginationType(
                current_page=offset // limit + 1,
                total_pages=(total_items + limit - 1) // limit,
                total_items=total_items,
                has_more=offset + len(items) < total_items,
            ),
        )

    @staticmethod
    def resolve_get_favorite_foods_single_vendor(
        _root, info, limit=50, skip=0
    ):
        account = _single_vendor_customer(info)
        favorite_ids = [str(value) for value in (account.favorite_products or [])]
        product_ids = [int(value) for value in favorite_ids]
        products_by_id = {
            str(product.pk): product
            for product in _product_queryset().filter(
                pk__in=product_ids,
                category__is_active=True,
                category__restaurant__isnull=True,
            )
        }
        favorites = [
            products_by_id[product_id]
            for product_id in favorite_ids
            if product_id in products_by_id
        ]
        for product in favorites:
            product.is_favourite = True

        limit = max(1, min(limit or 50, 50))
        offset = max(skip or 0, 0)
        return FavoriteFoodsResultType(
            success=True,
            message="Favorites loaded",
            data=favorites[offset : offset + limit],
        )

    @staticmethod
    def resolve_coupons_by_restaurant(_root, _info):
        return []

    @staticmethod
    def resolve_get_all_user_credits(_root, info):
        _single_vendor_customer(info)
        return UserCreditsType(credits=0)

    @staticmethod
    def resolve_fetch_category_details_by_store_id(
        _root, _info, store_id=None, restaurant_id=None
    ):
        target_id = store_id or restaurant_id
        queryset = Category.objects.filter(is_active=True)
        if target_id:
            try:
                queryset = queryset.filter(restaurant_id=int(target_id))
            except (TypeError, ValueError):
                queryset = queryset.none()
        return list(queryset.order_by("sort_order", "name"))

    @staticmethod
    def resolve_popular_items(
        _root, _info, restaurant_id=None, store_id=None, limit=10
    ):
        target_id = restaurant_id or store_id
        queryset = _product_queryset()
        if target_id:
            try:
                queryset = queryset.filter(category__restaurant_id=int(target_id))
            except (TypeError, ValueError):
                queryset = queryset.none()
        safe_limit = max(1, min(limit or 10, 50))
        return list(queryset[:safe_limit])

    @staticmethod
    def resolve_sub_categories(
        _root, _info, category_id=None, restaurant_id=None, store_id=None
    ):
        return []

    @staticmethod
    def resolve_public_configuration(_root, _info):
        configuration = StoreConfiguration.objects.filter(pk=1).first()
        return configuration or StoreConfiguration()

    resolve_configuration = resolve_public_configuration
    resolve_admin_configuration = resolve_public_configuration

    @staticmethod
    def resolve_web_notifications(_root, _info):
        return []

    @staticmethod
    def resolve_notifications(_root, _info):
        return []

    @staticmethod
    def resolve_orders(_root, _info, **kwargs):
        return []

    @staticmethod
    def resolve_get_users_past_orders(_root, info, limit=10, offset=0, page=1, **kwargs):
        account = _single_vendor_customer(info)
        limit = max(1, min(limit or 10, 50))
        offset = max(0, offset or 0)
        if page and page > 1:
            offset = (page - 1) * limit
        orders = list(
            SingleVendorOrder.objects.filter(customer=account).exclude(
                status__in=_ACTIVE_ORDER_STATUSES
            )
        )
        orders.extend(
            MultiVendorOrder.objects.filter(customer=account)
            .exclude(status__in=_ACTIVE_ORDER_STATUSES)
            .select_related("business__restaurant", "assigned_rider__account")
        )
        orders.sort(key=lambda order: order.created_at, reverse=True)
        return [
            _order_payload(order)
            for order in orders[offset : offset + limit]
        ]

    @staticmethod
    def resolve_get_users_active_orders(_root, info, limit=10, page=1, **kwargs):
        account = _single_vendor_customer(info)
        limit = max(1, min(limit or 10, 50))
        offset = (max(1, page or 1) - 1) * limit
        orders = list(
            SingleVendorOrder.objects.filter(
                customer=account,
                status__in=_ACTIVE_ORDER_STATUSES,
            )
        )
        orders.extend(
            MultiVendorOrder.objects.filter(
                customer=account,
                status__in=_ACTIVE_ORDER_STATUSES,
            ).select_related("business__restaurant", "assigned_rider__account")
        )
        orders.sort(key=lambda order: order.created_at, reverse=True)
        return [_order_payload(order) for order in orders[offset : offset + limit]]

    @staticmethod
    def resolve_get_user_cart(_root, info):
        return _cart_result(_single_vendor_customer(info))

    @staticmethod
    def resolve_calculate_checkout(
        _root, info, is_pickup=False, **_kwargs
    ):
        return _checkout_data(
            _single_vendor_customer(info),
            is_pickup=is_pickup,
        )

    @staticmethod
    def resolve_get_schedule_by_day(_root, _info):
        return []

    @staticmethod
    def resolve_recent_active_order(_root, info):
        account = _single_vendor_customer(info)
        orders = list(
            SingleVendorOrder.objects.filter(
                customer=account,
                status__in=_ACTIVE_ORDER_STATUSES,
            )
        )
        orders.extend(
            MultiVendorOrder.objects.filter(
                customer=account,
                status__in=_ACTIVE_ORDER_STATUSES,
            ).select_related("business__restaurant", "assigned_rider__account")
        )
        order = max(orders, key=lambda value: value.created_at) if orders else None
        return {
            "success": True,
            "message": "Active order found" if order else "No active orders",
            "raw_order": _order_payload(order) if order else None,
        }

    @staticmethod
    def resolve_order_details_page(_root, info, order_id):
        account = _single_vendor_customer(info)
        order = SingleVendorOrder.objects.filter(
            customer=account,
            order_id=order_id,
        ).first()
        if order is None:
            order = MultiVendorOrder.objects.select_related(
                "business__restaurant", "assigned_rider__account"
            ).filter(customer=account, order_id=order_id).first()
        try:
            order_pk = int(order_id)
        except (TypeError, ValueError):
            order_pk = None
        if order is None and order_pk is not None:
            order = SingleVendorOrder.objects.filter(
                customer=account,
                pk=order_pk,
            ).first()
            if order is None:
                order = MultiVendorOrder.objects.select_related(
                    "business__restaurant", "assigned_rider__account"
                ).filter(customer=account, pk=order_pk).first()
        if order is None:
            return OrderDetailsPageType(
                success=False,
                message="Order not found for this customer.",
            )

        payload = _order_payload(order)
        return OrderDetailsPageType(
            success=True,
            message="Order loaded",
            raw_order=payload,
            data=payload,
        )

    @staticmethod
    def resolve_order_tracking(_root, info, id):
        account = _single_vendor_customer(info)
        order = SingleVendorOrder.objects.filter(customer=account, order_id=id).first()
        if order is None:
            order = MultiVendorOrder.objects.select_related(
                "assigned_rider"
            ).filter(customer=account, order_id=id).first()
        if order is None:
            try:
                order_pk = int(id)
            except (TypeError, ValueError):
                order_pk = None
            if order_pk is not None:
                order = SingleVendorOrder.objects.filter(
                    customer=account,
                    pk=order_pk,
                ).first()
                if order is None:
                    order = MultiVendorOrder.objects.select_related(
                        "assigned_rider"
                    ).filter(customer=account, pk=order_pk).first()
        if order is None:
            return None
        rider_location = None
        if (
            order.assigned_rider_id
            and order.assigned_rider.latitude is not None
            and order.assigned_rider.longitude is not None
        ):
            rider_location = {
                "latitude": float(order.assigned_rider.latitude),
                "longitude": float(order.assigned_rider.longitude),
            }
        return OrderTrackingType(
            order_id=order.order_id,
            status=order.status,
            rider_location=rider_location,
        )

    @staticmethod
    def resolve_all_orders_without_pagination(_root, _info, **kwargs):
        return []

    @staticmethod
    def resolve_banners(_root, _info):
        return Banner.objects.filter(is_active=True)

    @staticmethod
    def resolve_cuisines(_root, _info):
        return Cuisine.objects.all().order_by("name")

    @staticmethod
    def resolve_attached_cuisines(_root, _info):
        return Cuisine.objects.filter(restaurants__is_active=True).distinct()

    @staticmethod
    def resolve_near_by_restaurants_cuisines(
        _root, _info, latitude=None, longitude=None, shop_type=None
    ):
        restaurants = _restaurants_for_shop(shop_type)
        return Cuisine.objects.filter(restaurants__in=restaurants).distinct()

    @staticmethod
    def resolve_near_by_restaurants_preview(
        _root, _info, latitude=None, longitude=None, page=1, limit=10, shop_type=None
    ):
        restaurants = list(_restaurants_for_shop(shop_type))
        if latitude is not None and longitude is not None:
            restaurants.sort(
                key=lambda restaurant: _distance_km(
                    restaurant, latitude, longitude
                )
            )
        return RestaurantsPreviewType(
            restaurants=_restaurant_page(restaurants, page, limit)
        )

    @staticmethod
    def resolve_most_ordered_restaurants_preview(
        _root, _info, latitude=None, longitude=None, page=1, limit=10, shop_type=None
    ):
        restaurants = list(
            _restaurants_for_shop(shop_type).order_by("-order_count", "name")
        )
        return _restaurant_page(restaurants, page, limit)

    @staticmethod
    def resolve_top_rated_vendors_preview(
        _root, _info, latitude=None, longitude=None
    ):
        return _restaurants_for_shop().order_by("-review_average", "name")[:10]

    @staticmethod
    def resolve_recent_order_restaurants_preview(
        _root, _info, latitude=None, longitude=None
    ):
        return []

    @staticmethod
    def resolve_fetch_all_shop_types(_root, _info):
        items = list(StoreShopType.objects.filter(is_active=True))
        total = len(items)
        return ShopTypesResult(
            data=items,
            total=total,
            total_count=total,
            page=1,
            current_page=1,
            page_size=total or 10,
            total_pages=1 if total else 0,
            has_next_page=False,
            has_prev_page=False,
        )

    @staticmethod
    def resolve_fetch_shop_types(_root, _info, filter=None, pagination=None):
        queryset = StoreShopType.objects.all().order_by("id")
        if filter:
            if filter.get("search"):
                queryset = queryset.filter(
                    name__icontains=filter["search"].strip()
                )
            if filter.get("is_active") is not None:
                queryset = queryset.filter(is_active=filter["is_active"])

        page = 1
        limit = 10
        if pagination:
            page = max(
                1, pagination.get("page_no") or pagination.get("page") or 1
            )
            limit = max(
                1,
                min(
                    pagination.get("page_size")
                    or pagination.get("limit")
                    or pagination.get("rows_per_page")
                    or 10,
                    50,
                ),
            )

        total_count = queryset.count()
        total_pages = (total_count + limit - 1) // limit
        start = (page - 1) * limit
        return ShopTypesResult(
            data=list(queryset[start : start + limit]),
            total=total_count,
            total_count=total_count,
            page=page,
            current_page=page,
            page_size=limit,
            total_pages=total_pages,
            has_next_page=page < total_pages,
            has_prev_page=page > 1,
        )

    @staticmethod
    def resolve_zones(_root, _info):
        return DeliveryZone.objects.all()

    @staticmethod
    def resolve_riders(_root, _info):
        return []

    @staticmethod
    def resolve_staffs(_root, _info):
        return []

    @staticmethod
    def resolve_get_active_orders(_root, _info, **kwargs):
        return ActiveOrdersResultType(total_count=0, orders=[])

    @staticmethod
    def resolve_get_dashboard_users(_root, _info):
        return DashboardUsersType(
            users_count=0,
            vendors_count=0,
            restaurants_count=Restaurant.objects.filter(is_active=True).count(),
            riders_count=0,
        )

    @staticmethod
    def resolve_get_dashboard_users_by_year(_root, _info, year=None):
        return DashboardUsersByYearType(
            users_count=[0] * 12,
            vendors_count=[0] * 12,
            restaurants_count=[0] * 12,
            riders_count=[0] * 12,
            percentage_change=DashboardPercentageChangeType(
                users_percent=0.0,
                vendors_percent=0.0,
                restaurants_percent=0.0,
                riders_percent=0.0,
            ),
        )

    @staticmethod
    def resolve_get_dashboard_orders_by_type(_root, _info):
        return DashboardOrdersByTypeResult(value=[], label=[])

    @staticmethod
    def resolve_get_dashboard_sales_by_type(_root, _info):
        return DashboardSalesByTypeResult(value=[], label=[])

    @staticmethod
    def resolve_vendors(_root, _info):
        return []

    @staticmethod
    def resolve_users(_root, _info):
        _require_admin(_info)
        return DemoAccount.objects.filter(
            role=DemoAccount.Role.CUSTOMER
        ).order_by("-created_at")

    @staticmethod
    def resolve_user(_root, _info, id):
        _require_admin(_info)
        return DemoAccount.objects.filter(
            pk=id,
            role=DemoAccount.Role.CUSTOMER,
        ).first()

    @staticmethod
    def resolve_users_paginated(
        _root,
        _info,
        page=1,
        limit=10,
        search=None,
        registration_method=None,
        status=None,
    ):
        _require_admin(_info)
        queryset = DemoAccount.objects.filter(
            role=DemoAccount.Role.CUSTOMER
        ).order_by("-created_at")
        if search and search.strip():
            queryset = queryset.filter(
                Q(name__icontains=search.strip())
                | Q(identifier__icontains=search.strip())
                | Q(phone__icontains=search.strip())
            )
        if status and status.strip().upper() in {"ACTIVE", "INACTIVE"}:
            queryset = queryset.filter(
                is_active=status.strip().upper() == "ACTIVE"
            )

        page_size = max(1, min(limit or 10, 50))
        current_page = max(1, page or 1)
        total_count = queryset.count()
        total_pages = (total_count + page_size - 1) // page_size
        start = (current_page - 1) * page_size

        return UsersPaginatedResult(
            data=list(queryset[start : start + page_size]),
            total_count=total_count,
            current_page=current_page,
            total_pages=total_pages,
        )

    @staticmethod
    def resolve_restaurant(_root, _info, id=None, slug=None):
        queryset = Restaurant.objects.prefetch_related("cuisines")
        if id is not None and str(id).strip():
            try:
                restaurant = queryset.filter(pk=int(id)).first()
                if restaurant:
                    return restaurant
            except (TypeError, ValueError):
                pass
            restaurant = queryset.filter(slug=str(id).strip()).first()
            if restaurant:
                return restaurant
        if slug and slug.strip():
            return queryset.filter(slug=slug.strip()).first()
        return None

    @staticmethod
    def resolve_restaurants(_root, _info):
        return Restaurant.objects.all().prefetch_related("cuisines").order_by("id")

    @staticmethod
    def resolve_restaurants_paginated(
        _root,
        _info,
        page=1,
        rows_per_page=10,
        limit=None,
        search=None,
        shop_type=None,
    ):
        queryset = Restaurant.objects.all().prefetch_related("cuisines").order_by("id")
        if shop_type and shop_type.strip():
            queryset = queryset.filter(shop_type__iexact=shop_type.strip())
        if search and search.strip():
            queryset = queryset.filter(name__icontains=search.strip())

        page_size = max(1, min(limit or rows_per_page or 10, 50))
        current_page = max(1, page or 1)
        total_count = queryset.count()
        total_pages = (total_count + page_size - 1) // page_size
        start = (current_page - 1) * page_size

        return RestaurantsPaginatedResult(
            data=list(queryset[start : start + page_size]),
            total_count=total_count,
            current_page=current_page,
            total_pages=total_pages,
        )

    @staticmethod
    def resolve_reviews_by_restaurant(
        _root, _info, restaurant=None, restaurant_id=None, slug=None
    ):
        target = restaurant or restaurant_id or slug
        rating_value = 0.0
        if target:
            found = None
            try:
                found = Restaurant.objects.filter(pk=int(target)).first()
            except (TypeError, ValueError):
                found = Restaurant.objects.filter(slug=str(target).strip()).first()
            if found:
                rating_value = float(getattr(found, "review_average", 0.0) or 0.0)

        return ReviewsByRestaurantResultType(
            reviews=[],
            ratings=rating_value,
            total=0,
            total_count=0,
        )

    @staticmethod
    def resolve_coupons(_root, _info):
        return []

    @staticmethod
    def resolve_tips(_root, _info):
        return TipStubType(
            id="1",
            tip_variations=[1.0, 2.0, 3.0],
            enabled=True,
        )

    @staticmethod
    def resolve_get_all_users_drop_down_search(_root, _info, **kwargs):
        return []

    @staticmethod
    def resolve_get_all_credits_records(_root, _info, **kwargs):
        return []

    @staticmethod
    def resolve_audit_logs(_root, _info, **kwargs):
        return AuditLogsResultType(
            audit_logs=[],
            total_count=0,
            current_page=1,
            total_pages=0,
        )

    @staticmethod
    def resolve_transaction_history(_root, _info, **kwargs):
        return TransactionHistoryResultType(
            data=[],
            pagination=_empty_pagination_meta(),
            total_count=0,
            current_page=1,
            total_pages=0,
        )

    @staticmethod
    def resolve_withdraw_requests(_root, _info, **kwargs):
        return WithdrawRequestsResultType(
            success=True,
            message="OK",
            data=[],
            pagination=_empty_pagination_meta(),
            total_count=0,
            current_page=1,
            total_pages=0,
        )

    @staticmethod
    def resolve_earnings(_root, _info, **kwargs):
        return EarningsResultType(
            success=True,
            message="OK",
            data=[],
            pagination=_empty_pagination_meta(),
            total_count=0,
            current_page=1,
            total_pages=0,
        )

    @staticmethod
    def resolve_get_all_subscription_plans(_root, _info):
        return SubscriptionPlansResultType(plans=[])

    @staticmethod
    def resolve_get_ticket_users(_root, _info, **kwargs):
        return TicketUsersResultType(
            users=[],
            data=[],
            docs_count=0,
            total_count=0,
            current_page=1,
            total_pages=0,
        )

    @staticmethod
    def resolve_get_single_user_support_tickets(
        _root, _info, input=None, user_id=None, page=1, limit=10
    ):
        filters = (input or {}).get("filters") or {}
        current_page = max(
            1,
            filters.get("page") or (input or {}).get("page") or page or 1,
        )
        return SingleUserSupportTicketsResultType(
            tickets=[],
            data=[],
            total_count=0,
            docs_count=0,
            current_page=current_page,
            total_pages=0,
        )
