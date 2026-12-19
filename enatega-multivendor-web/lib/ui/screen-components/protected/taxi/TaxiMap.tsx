"use client";

import { useEffect, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useTranslations } from "next-intl";
import { useTheme } from "@/lib/providers/ThemeProvider";
import { configureMapLibreWorker } from "@/lib/utils/configureMapLibreWorker";
import type { TaxiLatLng, TaxiNearbyDriver } from "@/lib/utils/taxi";

const LIGHT_STYLE = "https://tiles.openfreemap.org/styles/liberty";
const DARK_STYLE = "https://tiles.openfreemap.org/styles/dark";

interface TaxiMapProps {
  center: TaxiLatLng;
  user?: TaxiLatLng | null;
  taxis?: TaxiNearbyDriver[];
  pickup?: TaxiLatLng | null;
  dropoff?: TaxiLatLng | null;
  driver?: TaxiLatLng | null;
  fitPoints?: TaxiLatLng[];
  readOnly?: boolean;
  onMapClick?: (point: TaxiLatLng) => void;
  onPickupChange?: (point: TaxiLatLng) => void;
  onDropoffChange?: (point: TaxiLatLng) => void;
}

const toLngLat = (point: TaxiLatLng): [number, number] => [
  point.lng,
  point.lat,
];

const styleElement = (
  element: HTMLElement,
  styles: Partial<CSSStyleDeclaration>,
) => Object.assign(element.style, styles);

const createUserElement = () => {
  const element = document.createElement("div");
  element.setAttribute("aria-hidden", "true");
  styleElement(element, {
    width: "18px",
    height: "18px",
    borderRadius: "50%",
    background: "#2563eb",
    border: "3px solid #fff",
    boxShadow: "0 0 0 6px rgba(37,99,235,.25)",
  });
  return element;
};

const createPinElement = (color: string, label: string, text: string) => {
  const element = document.createElement("div");
  element.setAttribute("role", "img");
  element.setAttribute("aria-label", label);
  styleElement(element, { width: "30px", height: "30px", cursor: "grab" });
  // MapLibre owns the marker element's transform, so the pin shape is a child.
  const pin = document.createElement("div");
  styleElement(pin, {
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    width: "30px",
    height: "30px",
    boxSizing: "border-box",
    borderRadius: "50% 50% 50% 0",
    background: color,
    border: "3px solid #fff",
    boxShadow: "0 2px 8px rgba(0,0,0,.35)",
    transform: "rotate(-45deg)",
  });
  const inner = document.createElement("span");
  inner.textContent = text;
  styleElement(inner, {
    transform: "rotate(45deg)",
    color: "#fff",
    fontSize: "12px",
    fontWeight: "700",
  });
  pin.appendChild(inner);
  element.appendChild(pin);
  return element;
};

const createTaxiElement = (label: string, badge?: number) => {
  const element = document.createElement("button");
  element.type = "button";
  element.setAttribute("aria-label", label);
  styleElement(element, {
    position: "relative",
    width: "38px",
    height: "38px",
    borderRadius: "50%",
    border: "3px solid #fff",
    background: "#facc15",
    boxShadow: "0 2px 8px rgba(0,0,0,.35)",
    fontSize: "18px",
    lineHeight: "1",
    cursor: "pointer",
    padding: "0",
  });
  element.textContent = "🚕";
  if (badge !== undefined) {
    const badgeElement = document.createElement("span");
    badgeElement.textContent = String(badge);
    styleElement(badgeElement, {
      position: "absolute",
      right: "-6px",
      top: "-6px",
      minWidth: "18px",
      height: "18px",
      borderRadius: "9px",
      background: "#16a34a",
      color: "#fff",
      fontSize: "11px",
      fontWeight: "700",
      lineHeight: "18px",
    });
    element.appendChild(badgeElement);
  }
  return element;
};

export default function TaxiMap({
  center,
  user = null,
  taxis = [],
  pickup = null,
  dropoff = null,
  driver = null,
  fitPoints,
  readOnly = false,
  onMapClick,
  onPickupChange,
  onDropoffChange,
}: TaxiMapProps) {
  const t = useTranslations("Taxi");
  const { theme } = useTheme();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const userMarkerRef = useRef<maplibregl.Marker | null>(null);
  const pickupMarkerRef = useRef<maplibregl.Marker | null>(null);
  const dropoffMarkerRef = useRef<maplibregl.Marker | null>(null);
  const driverMarkerRef = useRef<maplibregl.Marker | null>(null);
  const taxiMarkersRef = useRef(new Map<string, maplibregl.Marker>());
  const centerRef = useRef(center);
  const themeRef = useRef(theme);
  const appliedThemeRef = useRef(theme);
  const clickRef = useRef(onMapClick);
  const pickupChangeRef = useRef(onPickupChange);
  const dropoffChangeRef = useRef(onDropoffChange);
  const [mapInstance, setMapInstance] = useState<maplibregl.Map | null>(null);
  const [isLoaded, setIsLoaded] = useState(false);
  const [hasError, setHasError] = useState(false);

  centerRef.current = center;
  themeRef.current = theme;
  clickRef.current = onMapClick;
  pickupChangeRef.current = onPickupChange;
  dropoffChangeRef.current = onDropoffChange;

  useEffect(() => {
    if (!containerRef.current) return undefined;
    configureMapLibreWorker();

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: themeRef.current === "dark" ? DARK_STYLE : LIGHT_STYLE,
      center: toLngLat(centerRef.current),
      zoom: 14,
      attributionControl: false,
    });
    mapRef.current = map;
    setMapInstance(map);
    map.addControl(
      new maplibregl.NavigationControl({ showCompass: false }),
      "top-right",
    );
    map.addControl(
      new maplibregl.AttributionControl({
        compact: true,
        customAttribution: "© OpenStreetMap contributors · © OpenMapTiles",
      }),
      "bottom-right",
    );
    map.on("load", () => setIsLoaded(true));
    map.on("error", () => setHasError(true));
    map.on("click", (event) => {
      const target = event.originalEvent.target as HTMLElement | null;
      if (target?.closest(".maplibregl-marker")) return;
      clickRef.current?.({ lat: event.lngLat.lat, lng: event.lngLat.lng });
    });

    const taxiMarkers = taxiMarkersRef.current;
    return () => {
      taxiMarkers.forEach((marker) => marker.remove());
      taxiMarkers.clear();
      [
        userMarkerRef,
        pickupMarkerRef,
        dropoffMarkerRef,
        driverMarkerRef,
      ].forEach((ref) => {
        ref.current?.remove();
        ref.current = null;
      });
      map.remove();
      mapRef.current = null;
      setMapInstance(null);
    };
  }, []);

  useEffect(() => {
    if (!mapInstance || appliedThemeRef.current === theme) return;
    appliedThemeRef.current = theme;
    mapInstance.setStyle(theme === "dark" ? DARK_STYLE : LIGHT_STYLE);
  }, [mapInstance, theme]);

  useEffect(() => {
    mapInstance?.easeTo({ center: [center.lng, center.lat] });
  }, [mapInstance, center.lat, center.lng]);

  useEffect(() => {
    if (!mapInstance) return;
    if (!user) {
      userMarkerRef.current?.remove();
      userMarkerRef.current = null;
      return;
    }
    if (!userMarkerRef.current) {
      userMarkerRef.current = new maplibregl.Marker({
        element: createUserElement(),
      })
        .setLngLat(toLngLat(user))
        .addTo(mapInstance);
    } else {
      userMarkerRef.current.setLngLat(toLngLat(user));
    }
  }, [mapInstance, user?.lat, user?.lng]);

  useEffect(() => {
    if (!mapInstance) return;
    const markers = taxiMarkersRef.current;
    const currentIds = new Set(taxis.map((taxi) => taxi.id));

    markers.forEach((marker, id) => {
      if (!currentIds.has(id)) {
        marker.remove();
        markers.delete(id);
      }
    });

    taxis.forEach((taxi) => {
      const popupText = `${taxi.vehicleDescription || t("taxi_label")} · ${t("seats_free", { count: taxi.seatsFree })}`;
      const existing = markers.get(taxi.id);
      if (existing) {
        existing.setLngLat([taxi.longitude, taxi.latitude]);
        existing.getPopup()?.setText(popupText);
        existing.getElement().setAttribute("aria-label", popupText);
        const badge = existing.getElement().querySelector("span");
        if (badge) badge.textContent = String(taxi.seatsFree);
        return;
      }
      const element = createTaxiElement(popupText, taxi.seatsFree);
      const marker = new maplibregl.Marker({ element })
        .setLngLat([taxi.longitude, taxi.latitude])
        .setPopup(
          new maplibregl.Popup({ offset: 24, closeButton: false }).setText(
            popupText,
          ),
        )
        .addTo(mapInstance);
      markers.set(taxi.id, marker);
    });
  }, [mapInstance, taxis, t]);

  useEffect(() => {
    if (!mapInstance) return;
    if (!pickup) {
      pickupMarkerRef.current?.remove();
      pickupMarkerRef.current = null;
      return;
    }
    if (!pickupMarkerRef.current) {
      const marker = new maplibregl.Marker({
        element: createPinElement("#16a34a", t("pickup_label"), "A"),
        anchor: "bottom",
        draggable: !readOnly,
      })
        .setLngLat(toLngLat(pickup))
        .addTo(mapInstance);
      marker.on("dragend", () => {
        const { lat, lng } = marker.getLngLat();
        pickupChangeRef.current?.({ lat, lng });
      });
      pickupMarkerRef.current = marker;
    } else {
      pickupMarkerRef.current.setLngLat(toLngLat(pickup));
    }
  }, [mapInstance, pickup?.lat, pickup?.lng, readOnly, t]);

  useEffect(() => {
    if (!mapInstance) return;
    if (!dropoff) {
      dropoffMarkerRef.current?.remove();
      dropoffMarkerRef.current = null;
      return;
    }
    if (!dropoffMarkerRef.current) {
      const marker = new maplibregl.Marker({
        element: createPinElement("#dc2626", t("dropoff_label"), "B"),
        anchor: "bottom",
        draggable: !readOnly,
      })
        .setLngLat(toLngLat(dropoff))
        .addTo(mapInstance);
      marker.on("dragend", () => {
        const { lat, lng } = marker.getLngLat();
        dropoffChangeRef.current?.({ lat, lng });
      });
      dropoffMarkerRef.current = marker;
    } else {
      dropoffMarkerRef.current.setLngLat(toLngLat(dropoff));
    }
  }, [mapInstance, dropoff?.lat, dropoff?.lng, readOnly, t]);

  useEffect(() => {
    if (!mapInstance) return;
    if (!driver) {
      driverMarkerRef.current?.remove();
      driverMarkerRef.current = null;
      return;
    }
    if (!driverMarkerRef.current) {
      driverMarkerRef.current = new maplibregl.Marker({
        element: createTaxiElement(t("your_taxi")),
      })
        .setLngLat(toLngLat(driver))
        .addTo(mapInstance);
    } else {
      driverMarkerRef.current.setLngLat(toLngLat(driver));
    }
  }, [mapInstance, driver?.lat, driver?.lng, t]);

  const fitKey = fitPoints
    ?.map((point) => `${point.lat},${point.lng}`)
    .join("|");
  useEffect(() => {
    if (!mapInstance || !fitPoints || fitPoints.length === 0) return;
    if (fitPoints.length === 1) {
      mapInstance.easeTo({ center: toLngLat(fitPoints[0]) });
      return;
    }
    const bounds = new maplibregl.LngLatBounds();
    fitPoints.forEach((point) => bounds.extend(toLngLat(point)));
    mapInstance.fitBounds(bounds, { padding: 70, maxZoom: 16, duration: 600 });
  }, [mapInstance, fitKey]);

  return (
    <div className="relative h-full w-full">
      <div
        ref={containerRef}
        className="h-full w-full"
        role="application"
        aria-label={t("map_label")}
      />
      {!isLoaded && !hasError && (
        <div className="absolute inset-0 animate-pulse bg-gray-100 dark:bg-gray-800" />
      )}
      {hasError && (
        <p
          role="alert"
          className="absolute left-3 right-3 top-3 z-10 rounded-lg bg-white/95 p-3 text-center text-sm text-red-700 shadow"
        >
          {t("map_error")}
        </p>
      )}
    </div>
  );
}
