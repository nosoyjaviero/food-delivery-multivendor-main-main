"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import type {
  IOrderEta,
  IRiderTrackingLocation,
} from "@/lib/utils/interfaces/orders.interface";
import {
  decodePolyline,
  trimPolylineToRider,
} from "@/lib/utils/methods/order-eta";
import { useTheme } from "@/lib/providers/ThemeProvider";
import { configureMapLibreWorker } from "@/lib/utils/configureMapLibreWorker";

interface MapTrackingProps {
  destination: { lat: number; lng: number };
  origin?: { lat: number; lng: number } | null;
  routeCoordinates?: { lat: number; lng: number }[] | null;
  height?: string;
  eta?: IOrderEta | null;
  riderLocation?: IRiderTrackingLocation | null;
  requireBackendRoute?: boolean;
}

const LIGHT_STYLE = "https://tiles.openfreemap.org/styles/liberty";
const DARK_STYLE = "https://tiles.openfreemap.org/styles/dark";

function MapTrackingComponent({
  destination,
  origin,
  routeCoordinates,
  height = "400px",
  eta,
  riderLocation,
  requireBackendRoute = false,
}: MapTrackingProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const [mapReady, setMapReady] = useState(false);
  const [mapError, setMapError] = useState(false);
  const { theme } = useTheme();

  const riderCoordinate = useMemo(() => {
    if (!riderLocation) return null;
    const lat = Number(riderLocation.latitude);
    const lng = Number(riderLocation.longitude);
    return Number.isFinite(lat) && Number.isFinite(lng) ? { lat, lng } : null;
  }, [riderLocation]);

  const route = useMemo(() => {
    if (routeCoordinates) return routeCoordinates;
    const decoded = decodePolyline(eta?.encodedPolyline);
    const trimmed = trimPolylineToRider(decoded, riderLocation);
    if (trimmed.length > 1) return trimmed;
    if (requireBackendRoute) return [];
    if (riderCoordinate) return [riderCoordinate, destination];
    return origin ? [origin, destination] : [];
  }, [
    destination,
    eta?.encodedPolyline,
    origin,
    routeCoordinates,
    requireBackendRoute,
    riderCoordinate,
    riderLocation,
  ]);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return undefined;
    configureMapLibreWorker();
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: theme === "dark" ? DARK_STYLE : LIGHT_STYLE,
      center: [destination.lng, destination.lat],
      zoom: 13,
      attributionControl: false,
    });
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    map.addControl(
      new maplibregl.AttributionControl({
        compact: true,
        customAttribution: "© OpenStreetMap contributors · © OpenMapTiles",
      }),
      "bottom-right",
    );
    map.on("load", () => setMapReady(true));
    map.on("error", () => setMapError(true));

    return () => {
      markersRef.current.forEach((marker) => marker.remove());
      markersRef.current = [];
      map.remove();
      mapRef.current = null;
      setMapReady(false);
    };
  }, [theme]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    markersRef.current.forEach((marker) => marker.remove());
    markersRef.current = [];

    const locations = [
      { point: destination, label: "Delivery", color: "#f4511e" },
      ...(origin
        ? [{ point: origin, label: "Store", color: "#2563eb" }]
        : []),
      ...(riderCoordinate
        ? [{ point: riderCoordinate, label: "Rider", color: "#16a34a" }]
        : []),
    ];
    locations.forEach(({ point, label, color }) => {
      const element = document.createElement("div");
      element.title = label;
      Object.assign(element.style, {
        width: "28px",
        height: "28px",
        borderRadius: "50% 50% 50% 0",
        background: color,
        border: "3px solid #fff",
        boxShadow: "0 2px 8px rgba(0,0,0,.35)",
        transform: "rotate(-45deg)",
      });
      markersRef.current.push(
        new maplibregl.Marker({ element, anchor: "bottom" })
          .setLngLat([point.lng, point.lat])
          .addTo(map),
      );
    });

    if (route.length > 1) {
      const sourceData = {
        type: "Feature" as const,
        properties: {},
        geometry: {
          type: "LineString" as const,
          coordinates: route.map((point) => [point.lng, point.lat]),
        },
      };
      if (map.getSource("delivery-route")) {
        (map.getSource("delivery-route") as maplibregl.GeoJSONSource).setData(
          sourceData,
        );
      } else {
        map.addSource("delivery-route", { type: "geojson", data: sourceData });
        map.addLayer({
          id: "delivery-route-line",
          type: "line",
          source: "delivery-route",
          paint: {
            "line-color": "#5AC12F",
            "line-opacity": 0.9,
            "line-width": 5,
          },
        });
      }
    } else {
      if (map.getLayer("delivery-route-line")) {
        map.removeLayer("delivery-route-line");
      }
      if (map.getSource("delivery-route")) {
        map.removeSource("delivery-route");
      }
    }

    const bounds = new maplibregl.LngLatBounds();
    route.forEach((point) => bounds.extend([point.lng, point.lat]));
    if (!route.length) {
      bounds.extend([destination.lng, destination.lat]);
      if (origin) bounds.extend([origin.lng, origin.lat]);
      if (riderCoordinate) {
        bounds.extend([riderCoordinate.lng, riderCoordinate.lat]);
      }
    }
    map.fitBounds(bounds, { padding: 48, maxZoom: 15, duration: 500 });
  }, [destination, mapReady, origin, riderCoordinate, route]);

  return (
    <div className="relative overflow-hidden rounded-b-2xl">
      <div ref={containerRef} className="w-full" style={{ height }} />
      {!mapReady && (
        <div
          className="absolute inset-0 flex items-center justify-center bg-gray-100/80 dark:bg-gray-900/80"
          aria-live="polite"
        >
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-gray-300 border-t-primary-color" />
        </div>
      )}
      {mapError && (
        <div className="absolute bottom-12 left-3 right-3 rounded bg-white/90 p-2 text-center text-xs text-red-800">
          The map could not be loaded. Check your internet connection.
        </div>
      )}
    </div>
  );
}

export default MapTrackingComponent;
