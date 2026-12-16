from django.conf import settings
from django.urls import path
from graphene_django.views import GraphQLView
from django.views.decorators.csrf import csrf_exempt

from catalog.map_views import (
    demo_dispatch,
    map_config,
    map_reverse_geocode,
    map_route,
    map_search,
)

urlpatterns = [
    path("graphql", csrf_exempt(GraphQLView.as_view(graphiql=False))),
    path("graphql/", csrf_exempt(GraphQLView.as_view(graphiql=False))),
    path("api/maps/config", map_config, name="map-config"),
    path("api/maps/search", map_search, name="map-search"),
    path("api/maps/reverse-geocode", map_reverse_geocode, name="map-reverse-geocode"),
    path("api/maps/route", map_route, name="map-route"),
    path("api/maps/demo-dispatch", demo_dispatch, name="map-demo-dispatch"),
]