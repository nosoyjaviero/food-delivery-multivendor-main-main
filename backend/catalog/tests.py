import json
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.core import signing
from django.core.management import call_command
from django.contrib.auth.hashers import make_password
from django.utils import timezone
from django.test import SimpleTestCase, TestCase, override_settings
from graphene_django.utils.testing import GraphQLTestCase

from accounts.models import DemoAccount
from .models import (
    Banner,
    BusinessProfile,
    Category,
    Cuisine,
    DeliveryZone,
    ExchangeRate,
    BusinessPushDevice,
    MultiVendorOrder,
    Product,
    ProductDeal,
    ProductVariation,
    Restaurant,
    RiderProfile,
    ShopType,
    StoreConfiguration,
)
from .services.rider_dispatch import RiderCandidate, rank_rider_candidates
from .services.exchange_rate import ExchangeRateUnavailable


class ExchangeRateApiTests(TestCase):
    @patch(
        "catalog.services.exchange_rate._fetch_hacienda_rate",
        return_value=(Decimal("439.8500"), Decimal("445.2700"), date(2026, 12, 17)),
    )
    def test_exchange_rate_endpoint_returns_official_buy_sell_and_date(self, fetch):
        response = self.client.get("/api/exchange-rate")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["baseCurrency"], "CRC")
        self.assertEqual(response.json()["quoteCurrency"], "USD")
        self.assertEqual(response.json()["sellRate"], "445.2700")
        self.assertEqual(response.json()["rateType"], "venta")
        self.assertEqual(response.json()["effectiveDate"], "2026-12-17")
        self.assertFalse(response.json()["isStale"])
        fetch.assert_called_once_with()

    @patch(
        "catalog.services.exchange_rate._fetch_hacienda_rate",
        side_effect=ExchangeRateUnavailable("Hacienda unavailable."),
    )
    def test_exchange_rate_endpoint_marks_last_good_value_as_stale(self, _fetch):
        rate = ExchangeRate.objects.create(
            buy_rate="439.8500",
            sell_rate="445.2700",
            effective_date=date(2026, 12, 16),
        )
        ExchangeRate.objects.filter(pk=rate.pk).update(
            fetched_at=timezone.now() - timedelta(days=1)
        )

        response = self.client.get("/api/exchange-rate")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["isStale"])
        self.assertEqual(response.json()["sellRate"], "445.2700")

    @patch(
        "catalog.services.exchange_rate._fetch_hacienda_rate",
        side_effect=ExchangeRateUnavailable("Hacienda unavailable."),
    )
    def test_exchange_rate_endpoint_returns_error_without_a_cached_rate(self, _fetch):
        response = self.client.get("/api/exchange-rate")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json()["error"]["code"], "EXCHANGE_RATE_UNAVAILABLE"
        )


class CurrencyConversionCommandTests(TestCase):
    def test_command_converts_current_catalog_and_rates_once(self):
        StoreConfiguration.objects.create(
            currency="USD",
            currency_symbol="$",
            delivery_rate="2.50",
        )
        owner = DemoAccount.objects.create(
            identifier="currency-owner@example.test",
            role=DemoAccount.Role.STORE,
            mode=DemoAccount.Mode.MULTI,
            password_hash="unused",
            name="Currency Owner",
        )
        restaurant = Restaurant.objects.create(
            name="Currency Kitchen",
            slug="currency-kitchen",
            minimum_order="10.00",
        )
        business = BusinessProfile.objects.create(
            owner=owner,
            name=restaurant.name,
            mode=BusinessProfile.Mode.MULTI,
            restaurant=restaurant,
            delivery_settings={"deliveryRate": "1.25"},
        )
        category = Category.objects.create(
            restaurant=restaurant,
            name="Meals",
            slug="currency-meals",
        )
        product = Product.objects.create(
            business=business,
            category=category,
            title="Currency Meal",
            slug="currency-meal",
        )
        variation = ProductVariation.objects.create(
            product=product,
            title="Regular",
            price="5.00",
        )
        fixed_deal = ProductDeal.objects.create(
            variation=variation,
            section=ProductDeal.Section.WEEKLY,
            discount_type=ProductDeal.DiscountType.FIXED,
            discount_value="1.00",
        )
        percentage_product = Product.objects.create(
            business=business,
            category=category,
            title="Percentage Meal",
            slug="percentage-meal",
        )
        percentage_variation = ProductVariation.objects.create(
            product=percentage_product,
            title="Regular",
            price="8.00",
        )
        percentage_deal = ProductDeal.objects.create(
            variation=percentage_variation,
            section=ProductDeal.Section.NEW_OFFERS,
            discount_type=ProductDeal.DiscountType.PERCENTAGE,
            discount_value="10.00",
        )
        rate = SimpleNamespace(
            sell_rate=Decimal("500.0000"),
            effective_date=date(2026, 12, 17),
        )

        with patch(
            "catalog.management.commands.convert_prices_to_crc.get_exchange_rate",
            return_value=(rate, False),
        ):
            call_command("convert_prices_to_crc", stdout=StringIO())

        configuration = StoreConfiguration.objects.get(pk=1)
        configuration.refresh_from_db()
        variation.refresh_from_db()
        fixed_deal.refresh_from_db()
        percentage_deal.refresh_from_db()
        restaurant.refresh_from_db()
        business.refresh_from_db()
        self.assertEqual(configuration.currency, "CRC")
        self.assertEqual(configuration.currency_symbol, "₡")
        self.assertEqual(configuration.delivery_rate, Decimal("1250.00"))
        self.assertEqual(variation.price, Decimal("2500.00"))
        self.assertEqual(fixed_deal.discount_value, Decimal("500.00"))
        self.assertEqual(percentage_deal.discount_value, Decimal("10.00"))
        self.assertEqual(restaurant.minimum_order, Decimal("5000.00"))
        self.assertEqual(business.delivery_settings["deliveryRate"], "625.00")

        with patch(
            "catalog.management.commands.convert_prices_to_crc.get_exchange_rate"
        ) as fetch:
            call_command("convert_prices_to_crc", stdout=StringIO())
        fetch.assert_not_called()


class MapApiTests(SimpleTestCase):
    @override_settings(MAPS_MODE="mock")
    def test_map_config_uses_free_style_and_mock_mode_by_default(self):
        response = self.client.get("/api/maps/config")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["mode"], "mock")
        self.assertEqual(
            response.json()["styleUrl"],
            "https://tiles.openfreemap.org/styles/liberty",
        )
        self.assertIn("OpenStreetMap", response.json()["attribution"])

    @override_settings(MAPS_MODE="mock")
    def test_mock_search_returns_fictional_costa_rica_locations(self):
        response = self.client.get("/api/maps/search", {"q": "Heredia"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["source"], "mock")
        self.assertEqual(
            response.json()["results"][0]["label"],
            "Parque Central, Heredia, Costa Rica",
        )

    @override_settings(MAPS_MODE="mock")
    def test_mock_reverse_geocode_does_not_mislabel_coordinates_as_an_address(self):
        response = self.client.get(
            "/api/maps/reverse-geocode",
            {"latitude": "8.6295", "longitude": "-83.1576"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        self.assertEqual(response.json()["data"]["status"], "ZERO_RESULTS")
        self.assertIsNone(response.json()["data"]["formattedAddress"])
        self.assertIsNone(response.json()["data"]["city"])

    @override_settings(MAPS_MODE="mock")
    def test_reverse_geocode_rejects_invalid_coordinates(self):
        response = self.client.get(
            "/api/maps/reverse-geocode",
            {"latitude": "91", "longitude": "0"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "INVALID_COORDINATES")

    @override_settings(MAPS_MODE="public")
    @patch(
        "catalog.services.map_provider._fetch_json",
        return_value={
            "display_name": "San José, Costa Rica",
            "address": {
                "road": "Avenida Central",
                "house_number": "101",
                "neighbourhood": "Catedral",
                "city": "San José",
                "state": "San José",
                "country": "Costa Rica",
            },
        },
    )
    def test_public_reverse_geocode_returns_address_and_city(self, fetch):
        response = self.client.get(
            "/api/maps/reverse-geocode",
            {
                "latitude": "9.9325",
                "longitude": "-84.0796",
                "language": "es",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["data"]["formattedAddress"],
            "Avenida Central 101, Catedral, San José, Costa Rica",
        )
        self.assertEqual(response.json()["data"]["city"], "San José")
        self.assertIn("accept-language=es", fetch.call_args.args[0])

    @override_settings(MAPS_MODE="mock")
    def test_mock_route_supports_each_vehicle_and_returns_geojson_order(self):
        routes = []
        for vehicle_type in ("bicycle", "motorbike", "car"):
            response = self.client.get(
                "/api/maps/route",
                {
                    "startLat": "9.9325",
                    "startLon": "-84.0796",
                    "endLat": "9.9982",
                    "endLon": "-84.1165",
                    "vehicleType": vehicle_type,
                },
            )
            self.assertEqual(response.status_code, 200)
            route = response.json()
            self.assertEqual(route["source"], "mock")
            self.assertEqual(route["vehicleType"], vehicle_type)
            self.assertEqual(route["coordinates"][0], [-84.0796, 9.9325])
            self.assertEqual(route["coordinates"][-1], [-84.1165, 9.9982])
            routes.append(route)

        self.assertGreater(
            routes[0]["durationSeconds"], routes[2]["durationSeconds"]
        )
        self.assertGreater(
            routes[2]["durationSeconds"], routes[1]["durationSeconds"]
        )

    @override_settings(MAPS_MODE="mock")
    def test_route_rejects_invalid_coordinates_or_vehicle_types(self):
        response = self.client.get(
            "/api/maps/route",
            {
                "startLat": "91",
                "startLon": "0",
                "endLat": "10",
                "endLon": "0",
                "vehicleType": "car",
            },
        )
        self.assertEqual(response.status_code, 400)

        response = self.client.get(
            "/api/maps/route",
            {
                "startLat": "10",
                "startLon": "0",
                "endLat": "10.1",
                "endLon": "0.1",
                "vehicleType": "truck",
            },
        )
        self.assertEqual(response.status_code, 400)

    @override_settings(MAPS_MODE="public")
    @patch(
        "catalog.services.map_provider._fetch_json",
        return_value=[
            {
                "display_name": "San José, Costa Rica",
                "lat": "9.9325",
                "lon": "-84.0796",
            }
        ],
    )
    def test_public_search_uses_nominatim_without_leaking_provider_urls(self, fetch):
        response = self.client.get("/api/maps/search", {"q": "San Jose centro"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["source"], "public")
        self.assertEqual(
            response.json()["results"][0]["latitude"],
            9.9325,
        )
        self.assertIn("nominatim.openstreetmap.org", fetch.call_args.args[0])

    @override_settings(MAPS_MODE="public")
    @patch(
        "catalog.services.map_provider._fetch_json",
        return_value={
            "code": "Ok",
            "routes": [
                {
                    "distance": 1234.5,
                    "duration": 600,
                    "geometry": {
                        "coordinates": [[-84.0796, 9.9325], [-84.1165, 9.9982]]
                    },
                    "legs": [
                        {
                            "steps": [
                                {"name": "Avenida Central"},
                                {"name": ""},
                                {"name": "Ruta Nacional 2"},
                                {"name": "Avenida Central"},
                            ]
                        }
                    ],
                }
            ],
        },
    )
    def test_public_route_parses_osrm_geojson_for_selected_vehicle(self, fetch):
        response = self.client.get(
            "/api/maps/route",
            {
                "startLat": "9.9325",
                "startLon": "-84.0796",
                "endLat": "9.9982",
                "endLon": "-84.1165",
                "vehicleType": "bicycle",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["distanceMeters"], 1234)
        self.assertEqual(response.json()["durationSeconds"], 600)
        self.assertEqual(
            response.json()["roadNames"],
            ["Avenida Central", "Ruta Nacional 2"],
        )
        self.assertEqual(response.json()["source"], "public")
        self.assertIn("routed-bike", fetch.call_args.args[0])
        self.assertIn("steps=true", fetch.call_args.args[0])

    @override_settings(MAPS_MODE="mock", DEBUG=True)
    def test_demo_dispatch_ranks_only_available_riders_and_does_not_assign(self):
        response = self.client.get("/api/maps/demo-dispatch")

        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertFalse(result["assigned"])
        self.assertEqual(
            [rider["vehicleType"] for rider in result["riders"]],
            ["motorbike", "car", "bicycle", "car"],
        )
        self.assertEqual(result["riders"][0]["id"], "demo-motorbike-near")
        self.assertEqual(result["riders"][-1]["id"], "demo-car-far-fast")

    @override_settings(MAPS_MODE="mock", DEBUG=False)
    def test_demo_dispatch_is_disabled_outside_debug(self):
        response = self.client.get("/api/maps/demo-dispatch")

        self.assertEqual(response.status_code, 404)


class RiderDispatchRankingTests(SimpleTestCase):
    def test_available_vehicle_types_rank_by_eta_inside_initial_radius(self):
        candidates = [
            RiderCandidate("bike", "bicycle", 2.0, 12, "central"),
            RiderCandidate("moto", "motorbike", 4.5, 8, "central"),
            RiderCandidate("car", "car", 1.0, 20, "central"),
            RiderCandidate("far-fast", "car", 6.0, 2, "central"),
            RiderCandidate("offline", "motorbike", 1.0, 1, "central", True, False),
            RiderCandidate("other-zone", "bicycle", 1.0, 1, "north"),
            RiderCandidate("truck", "pickup_truck", 1.0, 1, "central"),
        ]

        ranked = rank_rider_candidates(candidates, zone_id="central")

        self.assertEqual(
            [candidate.rider_id for candidate in ranked],
            ["moto", "bike", "car", "far-fast"],
        )

    def test_search_expands_to_fifteen_km_only_when_initial_radius_is_empty(self):
        candidates = [
            RiderCandidate("far-slow", "bicycle", 14.0, 35, "central"),
            RiderCandidate("far-fast", "car", 8.0, 12, "central"),
            RiderCandidate("too-far", "motorbike", 15.1, 5, "central"),
        ]

        ranked = rank_rider_candidates(candidates, zone_id="central")

        self.assertEqual(
            [candidate.rider_id for candidate in ranked],
            ["far-fast", "far-slow"],
        )

    def test_no_candidate_is_returned_when_all_riders_are_outside_maximum_radius(self):
        candidates = [
            RiderCandidate("outside", "car", 15.01, 1, "central"),
        ]

        self.assertEqual(
            rank_rider_candidates(candidates, zone_id="central"),
            [],
        )

    def test_invalid_radius_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            rank_rider_candidates(
                [],
                zone_id="central",
                initial_radius_km=16,
                maximum_radius_km=15,
            )


class SingleVendorDiscoveryTests(GraphQLTestCase):
    GRAPHQL_URL = "/graphql"

    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(
            name="Burgers",
            slug="burgers",
            description="Burgers made to order.",
        )
        cls.product = Product.objects.create(
            category=cls.category,
            title="Classic Burger",
            slug="classic-burger",
            description="A house favorite.",
        )
        cls.variation = ProductVariation.objects.create(
            product=cls.product,
            title="Regular",
            price="9.50",
        )
        ProductDeal.objects.create(
            variation=cls.variation,
            title="Weekly offer",
            section=ProductDeal.Section.WEEKLY,
            discount_type=ProductDeal.DiscountType.PERCENTAGE,
            discount_value="10.00",
        )
        Banner.objects.create(title="Welcome", file="https://example.com/banner.png")
        StoreConfiguration.objects.create(
            currency="CRC",
            currency_symbol="₡",
            delivery_rate="2.50",
        )
        restaurant = Restaurant.objects.create(
            name="Multi-vendor restaurant",
            slug="multi-vendor-restaurant",
        )
        Category.objects.create(
            restaurant=restaurant,
            name="Restaurant menu",
            slug="restaurant-menu",
        )

    def test_discovery_returns_categories_products_deals_and_banners(self):
        response = self.query(
            """
            query {
              singleVendorDiscovery(previewLimit: 1, dealLimit: 1) {
                catalogVersion
                banners { _id title file }
                categories {
                  id name itemCount
                  pagination { totalItems hasMore }
                  items {
                    id title categoryId
                    variations {
                      id title price isOutOfStock
                      deal { id discountType discountValue isActive }
                    }
                  }
                }
                deals {
                  limitedTime { totalCount hasMore }
                  weekly {
                    totalCount hasMore
                    items { id title categoryId }
                  }
                  newOffers { totalCount hasMore }
                }
              }
            }
            """
        )

        self.assertResponseNoErrors(response)
        discovery = response.json()["data"]["singleVendorDiscovery"]
        category = discovery["categories"][0]
        self.assertEqual(category["name"], "Burgers")
        self.assertEqual(category["items"][0]["title"], "Classic Burger")
        self.assertEqual(category["pagination"]["totalItems"], 1)
        self.assertFalse(category["pagination"]["hasMore"])
        self.assertEqual(
            category["items"][0]["variations"][0]["deal"]["discountType"],
            "PERCENTAGE",
        )
        self.assertEqual(
            discovery["deals"]["weekly"]["items"][0]["title"], "Classic Burger"
        )
        self.assertEqual(discovery["banners"][0]["title"], "Welcome")

    def test_discovery_excludes_restaurant_categories(self):
        response = self.query(
            """
            query {
              singleVendorDiscovery {
                categories { name }
              }
            }
            """
        )

        self.assertResponseNoErrors(response)
        categories = response.json()["data"]["singleVendorDiscovery"]["categories"]
        self.assertEqual([category["name"] for category in categories], ["Burgers"])

    def test_public_configuration_returns_firebase_web_push_values(self):
        StoreConfiguration.objects.update_or_create(
            pk=1,
            defaults={
                "firebase_vapid_key": "public-vapid-key",
                "measurement_id": "G-EXAMPLE",
            },
        )

        response = self.query(
            """
            query {
              configuration {
                vapidKey
                measurementId
              }
            }
            """
        )

        self.assertResponseNoErrors(response)
        configuration = response.json()["data"]["configuration"]
        self.assertEqual(configuration["vapidKey"], "public-vapid-key")
        self.assertEqual(configuration["measurementId"], "G-EXAMPLE")

    def test_category_items_match_web_query_and_support_pagination(self):
        Product.objects.create(
            category=self.category,
            title="Veggie Burger",
            slug="veggie-burger",
            description="A plant-based burger.",
        )
        query = """
            query CategoryItems(
              $categoryId: ID!, $skip: Int, $limit: Int, $search: String
            ) {
              getCategoryItemsSingleVendor(
                categoryId: $categoryId
                skip: $skip
                limit: $limit
                search: $search
              ) {
                categoryId
                categoryName
                items { id title image isOutOfStock }
                pagination { currentPage totalPages totalItems hasMore }
              }
            }
        """

        first_page = self.query(
            query,
            variables={
                "categoryId": str(self.category.pk),
                "skip": 0,
                "limit": 1,
            },
        )
        self.assertResponseNoErrors(first_page)
        first_result = first_page.json()["data"]["getCategoryItemsSingleVendor"]
        self.assertEqual(first_result["categoryName"], "Burgers")
        self.assertEqual(first_result["items"][0]["title"], "Classic Burger")
        self.assertEqual(first_result["pagination"]["totalItems"], 2)
        self.assertTrue(first_result["pagination"]["hasMore"])

        second_page = self.query(
            query,
            variables={
                "categoryId": str(self.category.pk),
                "skip": 1,
                "limit": 1,
            },
        )
        self.assertResponseNoErrors(second_page)
        second_result = second_page.json()["data"]["getCategoryItemsSingleVendor"]
        self.assertEqual(second_result["items"][0]["title"], "Veggie Burger")
        self.assertEqual(second_result["pagination"]["currentPage"], 2)
        self.assertEqual(second_result["pagination"]["totalPages"], 2)
        self.assertFalse(second_result["pagination"]["hasMore"])

        search_result = self.query(
            query,
            variables={
                "categoryId": str(self.category.pk),
                "skip": 0,
                "limit": 24,
                "search": "veggie",
            },
        )
        self.assertResponseNoErrors(search_result)
        search_items = search_result.json()["data"]["getCategoryItemsSingleVendor"][
            "items"
        ]
        self.assertEqual([item["title"] for item in search_items], ["Veggie Burger"])

    def test_public_configuration_returns_local_store_defaults(self):
        response = self.query(
            """
            query {
              configuration: publicConfiguration {
                _id currency currencySymbol deliveryRate
                twilioEnabled publishableKey appAmplitudeApiKey
                customerAppSentryUrl termsAndConditions privacyPolicy
                skipMobileVerification skipEmailVerification costType
              }
              shared: configuration {
                _id webClientID webAmplitudeApiKey googleMapLibraries
                googleColor webSentryUrl clientId firebaseKey authDomain
                projectId storageBucket msgSenderId appId
              }
            }
            """
        )

        self.assertResponseNoErrors(response)
        configuration = response.json()["data"]["configuration"]
        self.assertEqual(configuration["currency"], "CRC")
        self.assertEqual(configuration["currencySymbol"], "₡")
        self.assertEqual(configuration["deliveryRate"], 2.5)
        shared = response.json()["data"]["shared"]
        self.assertEqual(shared["_id"], configuration["_id"])
        self.assertEqual(shared["googleMapLibraries"], "places,drawing,geometry")


class SingleVendorCartCheckoutTests(GraphQLTestCase):
    GRAPHQL_URL = "/graphql"

    @classmethod
    def setUpTestData(cls):
        cls.account = DemoAccount.objects.create(
            identifier="cart-customer@example.test",
            role=DemoAccount.Role.CUSTOMER,
            mode=DemoAccount.Mode.SINGLE,
            password_hash="unused",
            name="Cart Customer",
        )
        cls.category = Category.objects.create(name="Burgers", slug="cart-burgers")
        cls.product = Product.objects.create(
            category=cls.category,
            title="Classic Burger",
            slug="cart-classic-burger",
        )
        cls.variation = ProductVariation.objects.create(
            product=cls.product,
            title="Regular",
            price="9.50",
        )
        cls.token = signing.dumps(str(cls.account.pk), salt="enatega.local.access")
        StoreConfiguration.objects.create(delivery_rate="2.50")

    @property
    def auth_headers(self):
        return {"Authorization": f"Bearer {self.token}"}

    def test_cart_schedule_checkout_and_order_history_match_web_documents(self):
        add_to_cart = self.query(
            """
            mutation UserCartData($input: CartInput!) {
              userCartData(input: $input) {
                success
                foods {
                  foodId foodTitle
                  variations {
                    _id variationId quantity unitPrice actualItemTotal itemTotal
                  }
                }
                discountedGrandTotal
              }
            }
            """,
            variables={
                "input": {
                    "food": [
                        {
                            "_id": str(self.product.pk),
                            "categoryId": str(self.category.pk),
                            "variation": {"_id": str(self.variation.pk), "count": 2},
                        }
                    ]
                }
            },
            headers=self.auth_headers,
        )
        self.assertResponseNoErrors(add_to_cart)
        cart = add_to_cart.json()["data"]["userCartData"]
        self.assertTrue(cart["success"])
        self.assertEqual(cart["foods"][0]["variations"][0]["quantity"], 2)
        self.assertEqual(cart["discountedGrandTotal"], 19)

        quantity_update = self.query(
            """
            mutation UpdateUserCartCount($input: UpdateCartCountInput!) {
              updateUserCartCount(input: $input) {
                success quantity itemTotal foodTotal grandTotal
              }
            }
            """,
            variables={
                "input": {
                    "variation_id": f"{self.product.pk}-{self.variation.pk}",
                    "foodId": str(self.product.pk),
                    "categoryId": str(self.category.pk),
                    "variationId": str(self.variation.pk),
                    "action": "decrease",
                    "count": 2,
                }
            },
            headers=self.auth_headers,
        )
        self.assertResponseNoErrors(quantity_update)
        self.assertEqual(
            quantity_update.json()["data"]["updateUserCartCount"]["grandTotal"],
            19,
        )

        checkout = self.query(
            """
            query CalculateCheckout($isPickup: Boolean) {
              calculateCheckout(isPickup: $isPickup) {
                success subtotal deliveryCharges grandTotal checkoutQuoteId
                items { foodId foodTitle quantity unitPrice itemTotal }
              }
              getScheduleByDay { date day dayId timings { id times { id startTime endTime maxOrder } } }
            }
            """,
            variables={"isPickup": True},
            headers=self.auth_headers,
        )
        self.assertResponseNoErrors(checkout)
        checkout_data = checkout.json()["data"]["calculateCheckout"]
        self.assertEqual(checkout_data["subtotal"], 19)
        self.assertEqual(checkout_data["grandTotal"], 19)
        self.assertTrue(checkout_data["checkoutQuoteId"])

        placed = self.query(
            """
            mutation PlaceOrder(
              $address: AddressInput!, $orderDate: String!, $checkoutQuoteId: String!
            ) {
              placeOrder(
                paymentMethod: "COD", address: $address, tipping: 0,
                orderDate: $orderDate, isPickedUp: true,
                checkoutQuoteId: $checkoutQuoteId, idempotencyKey: "cart-test-order"
              ) {
                _id orderId orderStatus orderDate expectedTime isPickedUp
              }
            }
            """,
            variables={
                "address": {
                    "label": "Pickup",
                    "deliveryAddress": "",
                    "details": "",
                    "longitude": "0",
                    "latitude": "0",
                },
                "orderDate": timezone.now().isoformat(),
                "checkoutQuoteId": checkout_data["checkoutQuoteId"],
            },
            headers=self.auth_headers,
        )
        self.assertResponseNoErrors(placed)
        order = placed.json()["data"]["placeOrder"]
        self.assertTrue(order["orderId"].startswith("SV-"))
        self.assertEqual(order["orderStatus"], "PENDING")
        self.assertTrue(order["isPickedUp"])

        history = self.query(
            """
            query SingleVendorActiveOrders($limit: Int, $page: Int) {
              getUsersActiveOrders(limit: $limit, page: $page) {
                _id orderId orderStatus createdAt orderDate expectedTime
                restaurant { name image }
              }
            }
            """,
            variables={"limit": 10, "page": 1},
            headers=self.auth_headers,
        )
        self.assertResponseNoErrors(history)
        self.assertEqual(
            history.json()["data"]["getUsersActiveOrders"][0]["orderId"],
            order["orderId"],
        )

        recent = self.query(
            """
            query SingleVendorRecentActiveOrder {
              recentActiveOrder {
                success
                rawOrder {
                  _id orderId orderStatus orderState orderAmount createdAt
                  expectedTime completionTime isPickedUp
                  restaurant { _id name image address }
                  deliveryAddress { deliveryAddress }
                  items { _id title quantity }
                  eta { phase estimatedArrivalAt windowStartAt windowEndAt }
                }
              }
            }
            """,
            headers=self.auth_headers,
        )
        self.assertResponseNoErrors(recent)
        self.assertEqual(
            recent.json()["data"]["recentActiveOrder"]["rawOrder"]["orderId"],
            order["orderId"],
        )

        details = self.query(
            """
            query OrderDetailsAndTracking($orderId: String!, $id: ID!) {
              orderDetailsPage(orderId: $orderId) {
                success
                rawOrder {
                  _id orderId orderStatus orderState paymentMethod paidAmount
                  orderAmount tipping taxationAmount createdAt orderDate
                  expectedTime isPickedUp deliveryType deliveryCharges
                  instructions
                  restaurant { name address location { coordinates } }
                  deliveryAddress { deliveryAddress details label location { coordinates } }
                  items {
                    _id food title description quantity variationTitle
                    variation { _id title price discounted }
                  }
                }
                data {
                  _id orderId orderStatus paymentStatus orderAmount
                  deliveryCharges deliveryDiscount couponDiscount tipping
                  taxationAmount itemsSubTotal isPickedUp
                  deliveryAddress { deliveryAddress details label }
                  items { _id food title image quantity foodTitle foodQuantity variationTotal }
                }
              }
              orderTracking(id: $id) { orderId status riderLocation { latitude longitude } }
            }
            """,
            variables={"orderId": order["orderId"], "id": order["_id"]},
            headers=self.auth_headers,
        )
        self.assertResponseNoErrors(details)
        details_data = details.json()["data"]
        self.assertTrue(details_data["orderDetailsPage"]["success"])
        self.assertEqual(
            details_data["orderDetailsPage"]["rawOrder"]["items"][0]["title"],
            "Classic Burger",
        )
        self.assertEqual(
            details_data["orderDetailsPage"]["data"]["items"][0]["quantity"],
            2,
        )
        self.assertIsNotNone(details_data["orderTracking"], details_data)
        self.assertEqual(details_data["orderTracking"]["orderId"], order["orderId"])

        cleared = self.query(
            "{ getUserCart { success foods { foodId } discountedGrandTotal } }",
            headers=self.auth_headers,
        )
        self.assertResponseNoErrors(cleared)
        self.assertEqual(cleared.json()["data"]["getUserCart"]["foods"], [])

    def test_support_ticket_listing_accepts_customer_web_selection(self):
        profile = self.query(
            """
            query SingleVendorProfile {
              profile {
                _id name phone phoneIsVerified email emailIsVerified
                notificationToken userType isActive stripe_plan_id
                isOrderNotification isOfferNotification
                addresses { _id label deliveryAddress details selected }
                favourite
              }
            }
            """,
            headers=self.auth_headers,
        )
        self.assertResponseNoErrors(profile)

        response = self.query(
            """
            query GetSingleUserSupportTickets($input: SingleUserSupportTicketsInput!) {
              getSingleUserSupportTickets(input: $input) {
                tickets {
                  _id title description status category orderId otherDetails
                  createdAt updatedAt user { _id name email phone }
                }
                docsCount totalPages currentPage
              }
            }
            """,
            variables={
                "input": {
                    "userId": str(self.account.pk),
                    "filters": {"page": 1, "limit": 10},
                }
            },
            headers=self.auth_headers,
        )
        self.assertResponseNoErrors(response)
        self.assertEqual(
            response.json()["data"]["getSingleUserSupportTickets"]["docsCount"],
            0,
        )

    def test_favorite_food_toggle_and_single_vendor_account_queries(self):
        toggled = self.query(
            """
            mutation ToggleFavoriteFood($id: ID!) {
              toggleFavoriteFoodSingleVendor(id: $id) {
                success message isFavorite
              }
            }
            """,
            variables={"id": str(self.product.pk)},
            headers=self.auth_headers,
        )
        self.assertResponseNoErrors(toggled)
        self.assertTrue(toggled.json()["data"]["toggleFavoriteFoodSingleVendor"]["isFavorite"])

        favorites = self.query(
            """
            query {
              getFavoriteFoodsSingleVendor(limit: 10, skip: 0) {
                success data { _id title image categoryId isFavourite variations { _id title price discounted } }
              }
              couponsbyRestaurant { _id title discount enabled couponType }
              getAllUserCredits { credits }
              getAllSubscriptionPlans {
                plans { id amount interval intervalCount productName productId discountPercent }
              }
            }
            """,
            headers=self.auth_headers,
        )
        self.assertResponseNoErrors(favorites)
        result = favorites.json()["data"]
        self.assertEqual(result["getFavoriteFoodsSingleVendor"]["data"][0]["_id"], str(self.product.pk))
        self.assertEqual(result["getAllUserCredits"]["credits"], 0)
        self.assertEqual(result["couponsbyRestaurant"], [])
        self.assertEqual(result["getAllSubscriptionPlans"]["plans"], [])

        removed = self.query(
            """
            mutation ToggleFavoriteFood($id: ID!) {
              toggleFavoriteFoodSingleVendor(id: $id) { success isFavorite }
            }
            """,
            variables={"id": str(self.product.pk)},
            headers=self.auth_headers,
        )
        self.assertResponseNoErrors(removed)
        self.assertFalse(removed.json()["data"]["toggleFavoriteFoodSingleVendor"]["isFavorite"])

    def test_customer_mode_does_not_block_single_vendor_storefront(self):
        self.account.mode = DemoAccount.Mode.MULTI
        self.account.save(update_fields=["mode"])

        response = self.query(
            """
            query {
              getUserCart { success foods { foodId } }
              calculateCheckout { success subtotal grandTotal }
              getUsersPastOrders(limit: 10, page: 1) { orderId }
              getUsersActiveOrders(limit: 10, page: 1) { orderId }
            }
            """,
            headers=self.auth_headers,
        )

        self.assertResponseNoErrors(response)
        data = response.json()["data"]
        self.assertTrue(data["getUserCart"]["success"])
        self.assertTrue(data["calculateCheckout"]["success"])
        self.assertEqual(data["getUsersPastOrders"], [])
        self.assertEqual(data["getUsersActiveOrders"], [])

    def test_product_detail_and_similar_foods_match_single_vendor_documents(self):
        similar_product = Product.objects.create(
            category=self.category,
            title="Veggie Burger",
            slug="cart-veggie-burger",
        )
        ProductVariation.objects.create(
            product=similar_product,
            title="Regular",
            price="8.00",
        )

        response = self.query(
            """
            query ProductDetails($foodId: ID!, $categoryId: ID) {
              getFoodDetails(foodId: $foodId, categoryId: $categoryId) {
                id title description image isPopular isOutOfStock cartQuantity
                usage ingredients nutritionDetail categoryId
                nutritions { name quantity }
                variations {
                  id title price isOutOfStock cartQuantity isSelected
                  actualUnitPrice discountedUnitPrice
                  deal { id discountType discountValue isActive }
                  addons {
                    id title description isSelected quantityMinimum quantityMaximum
                    options { id title description price isSelected }
                  }
                }
              }
              getSimilarFoods(foodId: $foodId, skip: 0, limit: 5) {
                items {
                  id title description image categoryId isOutOfStock
                  variations {
                    id title price isOutOfStock
                    deal { id discountType discountValue isActive }
                  }
                }
                pagination { totalItems hasMore }
              }
            }
            """,
            variables={
                "foodId": str(self.product.pk),
                "categoryId": str(self.category.pk),
            },
        )

        self.assertResponseNoErrors(response)
        data = response.json()["data"]
        self.assertEqual(data["getFoodDetails"]["id"], str(self.product.pk))
        self.assertEqual(data["getFoodDetails"]["variations"][0]["price"], 9.5)
        self.assertEqual(
            data["getSimilarFoods"]["items"][0]["id"],
            str(similar_product.pk),
        )
        self.assertEqual(
            data["getSimilarFoods"]["pagination"]["totalItems"],
            1,
        )

        wrong_category = Category.objects.create(
            name="Drinks",
            slug="cart-drinks",
        )
        mismatch = self.query(
            """
            query ProductByWrongCategory($foodId: ID!, $categoryId: ID) {
              getFoodDetails(foodId: $foodId, categoryId: $categoryId) { id }
            }
            """,
            variables={
                "foodId": str(self.product.pk),
                "categoryId": str(wrong_category.pk),
            },
        )
        self.assertResponseNoErrors(mismatch)
        self.assertIsNone(mismatch.json()["data"]["getFoodDetails"])


class MultiVendorDiscoveryTests(GraphQLTestCase):
    GRAPHQL_URL = "/graphql"

    @classmethod
    def setUpTestData(cls):
        cuisine = Cuisine.objects.create(
            name="Burgers",
            slug="burgers",
            description="Burgers and grills.",
            shop_type=Cuisine.ShopType.RESTAURANT,
        )
        cls.restaurant = Restaurant.objects.create(
            name="Enatega Grill",
            slug="enatega-grill",
            shop_type=Restaurant.ShopType.RESTAURANT,
            location={"coordinates": [-73.9, 40.7]},
            review_average="4.80",
            opening_times=[
                {
                    "day": "Monday",
                    "times": [
                        {"startTime": ["9", "00"], "endTime": ["21", "00"]}
                    ],
                }
            ],
        )
        cls.restaurant.cuisines.add(cuisine)
        cls.category = Category.objects.create(
            restaurant=cls.restaurant,
            name="Burgers",
            slug="burgers",
        )
        cls.product = Product.objects.create(
            category=cls.category,
            title="Classic Burger",
            slug="classic-burger",
            description="A house favorite.",
            image="https://example.com/burger.png",
        )
        ProductVariation.objects.create(
            product=cls.product,
            title="Regular",
            price="9.50",
        )
        ShopType.objects.create(name="Restaurants", slug="restaurant")
        cls.zone = DeliveryZone.objects.create(
            title="Central",
            description="Local delivery area.",
            location={
                "coordinates": [
                    [
                        [-1, -1],
                        [1, -1],
                        [1, 1],
                        [-1, 1],
                        [-1, -1],
                    ]
                ]
            },
        )
        Banner.objects.create(
            title="Welcome",
            slug="welcome",
            shop_type="restaurant",
            file="https://example.com/banner.png",
        )

    def test_multivendor_home_queries_return_restaurants_cuisines_and_shop_types(self):
        response = self.query(
            """
            query {
              banners { _id title slug shopType }
              attachedCuisines { _id name shopType }
              nearByRestaurantsCuisines(shopType: "restaurant") {
                _id name shopType
              }
              nearByRestaurantsPreview(
                latitude: 40.7, longitude: -73.9, page: 1, limit: 6
              ) {
                restaurants {
                  _id name shopType minimumOrder deliveryTime reviewAverage
                  location { coordinates }
                  cuisines
                  openingTimes { day times { startTime endTime } }
                  isAvailable isActive
                }
              }
              mostOrderedRestaurantsPreview(
                latitude: 40.7, longitude: -73.9, page: 1, limit: 6
              ) { _id name }
              topRatedVendorsPreview(latitude: 40.7, longitude: -73.9) {
                _id name reviewAverage
              }
              fetchAllShopTypes {
                data { _id image name slug }
              }
            }
            """
        )

        self.assertResponseNoErrors(response)
        data = response.json()["data"]
        self.assertEqual(data["banners"][0]["slug"], "welcome")
        self.assertEqual(data["attachedCuisines"][0]["name"], "Burgers")
        restaurant = data["nearByRestaurantsPreview"]["restaurants"][0]
        self.assertEqual(restaurant["name"], "Enatega Grill")
        self.assertEqual(restaurant["location"]["coordinates"], [-73.9, 40.7])
        self.assertEqual(restaurant["openingTimes"][0]["day"], "Monday")
        self.assertEqual(
            data["nearByRestaurantsCuisines"][0]["shopType"], "restaurant"
        )
        self.assertEqual(data["fetchAllShopTypes"]["data"][0]["slug"], "restaurant")

    def test_restaurant_detail_returns_categories_with_menu_products(self):
        response = self.query(
            """
            query RestaurantMenu($id: ID!) {
              restaurant(id: $id) {
                _id
                categories {
                  _id
                  title
                  foods {
                    _id
                    title
                    description
                    image
                    variations { _id title price }
                  }
                }
              }
            }
            """,
            variables={"id": str(self.restaurant.id)},
        )

        self.assertResponseNoErrors(response)
        categories = response.json()["data"]["restaurant"]["categories"]
        self.assertEqual(categories[0]["title"], "Burgers")
        self.assertEqual(categories[0]["foods"][0]["title"], "Classic Burger")
        self.assertEqual(
            categories[0]["foods"][0]["variations"][0]["price"],
            9.5,
        )

    def test_zones_query_returns_delivery_zone_geometry(self):
        response = self.query(
            """
            query {
              zones {
                _id title description isActive
                location { coordinates }
              }
            }
            """
        )

        self.assertResponseNoErrors(response)
        zones = response.json()["data"]["zones"]
        self.assertEqual(len(zones), 1)
        self.assertEqual(zones[0]["_id"], str(self.zone.pk))
        self.assertTrue(zones[0]["isActive"])
        self.assertEqual(
            zones[0]["location"]["coordinates"],
            self.zone.location["coordinates"],
        )


class BusinessPortalApiTests(TestCase):
    def setUp(self):
        self.zone = DeliveryZone.objects.create(title="Downtown")
        self.owner = DemoAccount.objects.create(
            identifier="owner@example.test",
            role=DemoAccount.Role.STORE,
            mode=DemoAccount.Mode.MULTI,
            password_hash=make_password("owner-password"),
            name="Store Owner",
        )
        self.restaurant = Restaurant.objects.create(
            name="Portal Kitchen",
            slug="portal-kitchen",
            location={"coordinates": [-84.0, 9.0]},
            tax="5.00",
        )
        StoreConfiguration.objects.create(delivery_rate="2.00")
        self.business = BusinessProfile.objects.create(
            owner=self.owner,
            name=self.restaurant.name,
            mode=BusinessProfile.Mode.MULTI,
            restaurant=self.restaurant,
            delivery_zone=self.zone,
        )
        self.customer = DemoAccount.objects.create(
            identifier="customer@example.test",
            role=DemoAccount.Role.CUSTOMER,
            mode=DemoAccount.Mode.MULTI,
            password_hash=make_password("customer-password"),
            name="Portal Customer",
        )
        self.category = Category.objects.create(
            restaurant=self.restaurant,
            name="Meals",
            slug="meals",
        )
        self.product = Product.objects.create(
            business=self.business,
            category=self.category,
            title="Rice Bowl",
            slug="portal-rice-bowl",
        )
        self.variation = ProductVariation.objects.create(
            product=self.product,
            title="Regular",
            price="5.00",
        )
        self.owner_token = signing.dumps(
            str(self.owner.pk), salt="enatega.local.access"
        )
        self.customer_token = signing.dumps(
            str(self.customer.pk), salt="enatega.local.access"
        )

    def _api(self, path, method="get", data=None, token=None):
        request = getattr(self.client, method)
        kwargs = {}
        if token:
            kwargs["HTTP_AUTHORIZATION"] = f"Bearer {token}"
        if data is not None:
            kwargs.update(
                data=json.dumps(data),
                content_type="application/json",
            )
        return request(path, **kwargs)

    def test_registration_login_and_business_product_isolation(self):
        registered = self._api(
            "/api/portal/auth/register",
            "post",
            {
                "name": "First Owner",
                "businessName": "First Shop",
                "identifier": "first@example.test",
                "password": "secure-pass-123",
                "mode": "MULTI",
            },
        )
        self.assertEqual(registered.status_code, 201)
        token = registered.json()["token"]
        self.assertEqual(registered.json()["user"]["businessName"], "First Shop")

        product = self._api(
            "/api/portal/products",
            "post",
            {
                "title": "Fresh Juice",
                "categoryName": "Drinks",
                "price": "3.25",
            },
            token,
        )
        self.assertEqual(product.status_code, 201, product.content)
        self.assertEqual(product.json()["product"]["title"], "Fresh Juice")
        variation_id = product.json()["product"]["variations"][0]["id"]

        offer = self._api(
            "/api/portal/offers",
            "post",
            {
                "title": "Launch discount",
                "variationId": variation_id,
                "section": "NEW_OFFERS",
                "discountType": "PERCENTAGE",
                "discountValue": 10,
                "isActive": True,
            },
            token,
        )
        self.assertEqual(offer.status_code, 201, offer.content)
        offer_id = offer.json()["offer"]["id"]
        offers = self._api("/api/portal/offers", token=token)
        self.assertEqual(offers.json()["offers"][0]["title"], "Launch discount")
        updated_offer = self._api(
            f"/api/portal/offers/{offer_id}",
            "put",
            {"discountValue": 15, "isActive": False},
            token,
        )
        self.assertEqual(updated_offer.status_code, 200)
        self.assertFalse(updated_offer.json()["offer"]["isActive"])
        deleted_offer = self._api(
            f"/api/portal/offers/{offer_id}",
            "delete",
            token=token,
        )
        self.assertEqual(deleted_offer.status_code, 200)

        rider = self._api(
            "/api/portal/riders",
            "post",
            {
                "name": "New Rider",
                "identifier": "rider@example.test",
                "password": "rider-pass-123",
                "phone": "+506 5555",
                "vehicleType": "motorbike",
                "isAvailable": True,
                "latitude": 9,
                "longitude": -84,
            },
            token,
        )
        self.assertEqual(rider.status_code, 201, rider.content)
        rider_id = rider.json()["rider"]["id"]
        updated_rider = self._api(
            f"/api/portal/riders/{rider_id}",
            "put",
            {"isAvailable": False, "latitude": 9.1, "longitude": -84.1},
            token,
        )
        self.assertEqual(updated_rider.status_code, 200, updated_rider.content)
        self.assertFalse(updated_rider.json()["rider"]["isAvailable"])

        other = self._api(
            "/api/portal/auth/register",
            "post",
            {
                "name": "Second Owner",
                "businessName": "Second Shop",
                "identifier": "second@example.test",
                "password": "secure-pass-456",
                "mode": "MULTI",
            },
        )
        self.assertEqual(other.status_code, 201)
        other_products = self._api(
            "/api/portal/products",
            token=other.json()["token"],
        )
        self.assertEqual(other_products.status_code, 200)
        self.assertEqual(other_products.json()["products"], [])

        login = self._api(
            "/api/portal/auth/login",
            "post",
            {
                "identifier": "first@example.test",
                "password": "secure-pass-123",
            },
        )
        self.assertEqual(login.status_code, 200)
        denied = self._api("/api/portal/products")
        self.assertEqual(denied.status_code, 401)

    def test_delivery_settings_update_storefront_and_reject_invalid_values(self):
        response = self._api(
            "/api/portal/settings",
            "put",
            {
                "businessName": "Updated Kitchen",
                "minimumOrder": "15.00",
                "deliveryTime": 45,
                "freeDelivery": True,
            },
            self.owner_token,
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.restaurant.refresh_from_db()
        self.assertEqual(self.restaurant.name, "Updated Kitchen")
        self.assertEqual(self.restaurant.minimum_order, 15)
        self.assertEqual(self.restaurant.delivery_time, 45)
        self.assertTrue(self.restaurant.free_delivery)

        invalid = self._api(
            "/api/portal/settings",
            "put",
            {"businessName": "Should Roll Back", "deliveryTime": 500},
            self.owner_token,
        )
        self.assertEqual(invalid.status_code, 400)
        self.business.refresh_from_db()
        self.assertEqual(self.business.name, "Updated Kitchen")

    def test_multivendor_checkout_is_listed_and_best_rider_is_assigned(self):
        near_rider = DemoAccount.objects.create(
            identifier="near-rider@example.test",
            role=DemoAccount.Role.RIDER,
            mode=DemoAccount.Mode.MULTI,
            password_hash=make_password("rider-password"),
            name="Near Rider",
        )
        far_rider = DemoAccount.objects.create(
            identifier="far-rider@example.test",
            role=DemoAccount.Role.RIDER,
            mode=DemoAccount.Mode.MULTI,
            password_hash=make_password("rider-password"),
            name="Far Rider",
        )
        RiderProfile.objects.create(
            account=near_rider,
            business=self.business,
            zone=self.zone,
            vehicle_type=RiderProfile.VehicleType.MOTORBIKE,
            is_available=True,
            latitude="9.001000",
            longitude="-84.001000",
        )
        RiderProfile.objects.create(
            account=far_rider,
            business=self.business,
            zone=self.zone,
            vehicle_type=RiderProfile.VehicleType.CAR,
            is_available=True,
            latitude="9.040000",
            longitude="-84.040000",
        )
        response = self.client.post(
            "/graphql",
            data=json.dumps(
                {
                    "query": """
                      mutation PlaceOrder(
                        $restaurant: String!, $orderInput: [OrderInput!]!,
                        $address: AddressInput!, $orderDate: String!
                      ) {
                        placeOrder(
                          restaurant: $restaurant, orderInput: $orderInput,
                          paymentMethod: "COD", tipping: 1, taxationAmount: 0.5,
                          address: $address, orderDate: $orderDate,
                          isPickedUp: false, deliveryCharges: 2
                        ) {
                          orderId orderStatus orderAmount
                          restaurant { name }
                          items { title quantity variation { price } }
                        }
                      }
                    """,
                    "variables": {
                        "restaurant": str(self.restaurant.pk),
                        "orderInput": [
                            {
                                "food": str(self.product.pk),
                                "variation": str(self.variation.pk),
                                "quantity": 2,
                                "addons": [],
                            }
                        ],
                        "address": {
                            "label": "Home",
                            "deliveryAddress": "Main Street",
                            "details": "",
                            "longitude": "-84.0",
                            "latitude": "9.0",
                        },
                        "orderDate": timezone.now().isoformat(),
                    },
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.customer_token}",
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertNotIn("errors", payload, payload)
        placed = payload["data"]["placeOrder"]
        self.assertEqual(placed["orderStatus"], "PENDING")
        self.assertEqual(placed["orderAmount"], 13.5)
        self.assertEqual(placed["items"][0]["variation"]["price"], 5)

        orders = self._api(
            "/api/portal/orders",
            token=self.owner_token,
        )
        self.assertEqual(orders.status_code, 200)
        self.assertEqual(orders.json()["orders"][0]["id"], placed["orderId"])

        assigned = self._api(
            f"/api/portal/orders/{placed['orderId']}/assign-best-rider",
            "post",
            {},
            self.owner_token,
        )
        self.assertEqual(assigned.status_code, 200, assigned.content)
        self.assertEqual(
            assigned.json()["assignedRider"]["id"], str(near_rider.pk)
        )
        near_rider_profile = RiderProfile.objects.get(account=near_rider)
        self.assertFalse(near_rider_profile.is_available)
        tracking = self.client.post(
            "/graphql",
            data=json.dumps(
                {
                    "query": """
                      query TrackMultiOrder($orderId: String!, $id: ID!) {
                        getUsersActiveOrders(limit: 10, page: 1) {
                          orderId restaurant { name } items { title quantity }
                        }
                        orderDetailsPage(orderId: $orderId) {
                          success rawOrder {
                            orderId restaurant { name }
                            items { title variation { price discounted } }
                          }
                        }
                        orderTracking(id: $id) {
                          orderId status riderLocation { latitude longitude }
                        }
                      }
                    """,
                    "variables": {
                        "orderId": placed["orderId"],
                        "id": placed["orderId"],
                    },
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.customer_token}",
        )
        self.assertEqual(tracking.status_code, 200)
        tracking_data = tracking.json()
        self.assertNotIn("errors", tracking_data, tracking_data)
        tracked_order = tracking_data["data"]["orderDetailsPage"]["rawOrder"]
        self.assertEqual(tracked_order["restaurant"]["name"], "Portal Kitchen")
        self.assertEqual(tracked_order["items"][0]["variation"]["price"], 5)
        self.assertEqual(
            tracking_data["data"]["orderTracking"]["riderLocation"]["latitude"],
            9.001,
        )

        transition = self._api(
            f"/api/portal/orders/{placed['orderId']}",
            "patch",
            {"status": "CONFIRMED"},
            self.owner_token,
        )
        self.assertEqual(transition.status_code, 200)
        invalid_transition = self._api(
            f"/api/portal/orders/{placed['orderId']}",
            "patch",
            {"status": "DELIVERED"},
            self.owner_token,
        )
        self.assertEqual(invalid_transition.status_code, 409)

        device = self._api(
            "/api/portal/notifications/devices",
            "post",
            {
                "expoPushToken": "ExponentPushToken[test-device]",
                "platform": "android",
            },
            self.owner_token,
        )
        self.assertEqual(device.status_code, 201, device.content)
        with patch(
            "catalog.services.business_notifications._post_expo_messages",
            return_value={"data": [{"status": "ok"}]},
        ) as send_push:
            with self.captureOnCommitCallbacks(execute=True):
                payment_update = self._api(
                    f"/api/portal/orders/{placed['orderId']}",
                    "patch",
                    {"paymentStatus": "PAID"},
                    self.owner_token,
                )
            self.assertEqual(payment_update.status_code, 200)
            self.assertEqual(payment_update.json()["order"]["paymentStatus"], "PAID")
            self.assertEqual(send_push.call_count, 1)
            self.assertEqual(
                send_push.call_args.args[0][0]["data"]["event"], "payment"
            )

        removed = self._api(
            "/api/portal/notifications/devices",
            "delete",
            {"expoPushToken": "ExponentPushToken[test-device]"},
            self.owner_token,
        )
        self.assertEqual(removed.status_code, 200)
        self.assertTrue(removed.json()["deleted"])
