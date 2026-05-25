from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import (
    AMAP_API_KEY,
    AMAP_BASE_URL,
    AMAP_DEFAULT_CITY,
    AMAP_TIMEOUT_SECONDS,
    REDIS_MAP_TTL_SECONDS,
)
from app.models.schemas import HotelItem, Itinerary, SpotItem, TransportItem
from app.services.cache_service import get_cached_json, set_cached_json


logger = logging.getLogger(__name__)


def _ensure_amap_api_key() -> None:
    """确保当前环境已经配置高德地图 Key。"""
    if not AMAP_API_KEY:
        raise RuntimeError("当前环境未配置 AMAP_API_KEY，无法调用高德地图服务。")


def _build_client() -> httpx.Client:
    """创建访问高德 HTTP API 的客户端。"""
    return httpx.Client(timeout=AMAP_TIMEOUT_SECONDS)


def _request_amap(path: str, params: dict[str, Any]) -> dict[str, Any]:
    """调用高德地图 API 并返回 JSON 结果。"""
    _ensure_amap_api_key()

    request_params = {
        "key": AMAP_API_KEY,
        **params,
    }

    with _build_client() as client:
        response = client.get(f"{AMAP_BASE_URL}{path}", params=request_params)
        response.raise_for_status()
        payload = response.json()

    if payload.get("status") != "1":
        info = payload.get("info", "未知错误")
        raise RuntimeError(f"高德地图接口调用失败：{info}")

    return payload


def _parse_float(value: str | None) -> float | None:
    """把字符串安全转换成浮点数。"""
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _split_location(location: str | None) -> tuple[float | None, float | None]:
    """把高德返回的 '经度,纬度' 文本拆成两个浮点数。"""
    if not location or "," not in location:
        return None, None

    longitude_text, latitude_text = location.split(",", 1)
    return _parse_float(latitude_text), _parse_float(longitude_text)


def _normalize_cache_text(value: str | None) -> str:
    """把缓存 key 里用到的文本做简单标准化。"""
    if value is None:
        return ""
    return value.strip().lower()


def geocode_address(address: str, city: str | None = None) -> dict[str, Any] | None:
    """根据地址获取经纬度信息。"""
    cache_key = (
        f"map:geocode:{_normalize_cache_text(address)}:{_normalize_cache_text(city or AMAP_DEFAULT_CITY)}"
    )
    cached_value = get_cached_json(cache_key)
    if cached_value is not None:
        logger.info("map geocode cache hit: address=%s city=%s", address, city or AMAP_DEFAULT_CITY)
        return cached_value
    logger.info("map geocode cache miss: address=%s city=%s", address, city or AMAP_DEFAULT_CITY)

    payload = _request_amap(
        "/geocode/geo",
        {
            "address": address,
            "city": city or AMAP_DEFAULT_CITY,
        },
    )

    geocodes = payload.get("geocodes", [])
    if not geocodes:
        return None

    first = geocodes[0]
    latitude, longitude = _split_location(first.get("location"))
    result = {
        "formatted_address": first.get("formatted_address", address),
        "province": first.get("province"),
        "city": first.get("city"),
        "district": first.get("district"),
        "adcode": first.get("adcode"),
        "latitude": latitude,
        "longitude": longitude,
    }
    set_cached_json(cache_key, result, expire_seconds=REDIS_MAP_TTL_SECONDS)
    return result


def search_places(
    keyword: str,
    city: str | None = None,
    page_size: int = 5,
    types: str | None = None,
) -> list[dict[str, Any]]:
    """根据关键词搜索 POI，可按类型过滤。"""
    types_suffix = f":{_normalize_cache_text(types)}" if types else ""
    cache_key = (
        f"map:place:{_normalize_cache_text(keyword)}:{_normalize_cache_text(city or AMAP_DEFAULT_CITY)}:{page_size}{types_suffix}"
    )
    cached_value = get_cached_json(cache_key)
    if cached_value is not None:
        logger.info("map place cache hit: keyword=%s city=%s", keyword, city or AMAP_DEFAULT_CITY)
        return cached_value
    logger.info("map place cache miss: keyword=%s city=%s", keyword, city or AMAP_DEFAULT_CITY)

    request_params: dict[str, Any] = {
        "keywords": keyword,
        "city": city or AMAP_DEFAULT_CITY,
        "offset": page_size,
        "page": 1,
        "extensions": "all",
    }
    if types:
        request_params["types"] = types

    payload = _request_amap("/place/text", request_params)

    pois = payload.get("pois", [])
    results: list[dict[str, Any]] = []
    for poi in pois:
        latitude, longitude = _split_location(poi.get("location"))
        photos = poi.get("photos") if isinstance(poi.get("photos"), list) else []
        first_photo = photos[0] if photos and isinstance(photos[0], dict) else {}
        results.append(
            {
                "name": poi.get("name"),
                "address": poi.get("address"),
                "cityname": poi.get("cityname"),
                "adname": poi.get("adname"),
                "type": poi.get("type"),
                "poi_id": poi.get("id"),
                "image_url": first_photo.get("url"),
                "latitude": latitude,
                "longitude": longitude,
            }
        )

    set_cached_json(cache_key, results, expire_seconds=REDIS_MAP_TTL_SECONDS)
    return results


def estimate_route(
    origin_longitude: float,
    origin_latitude: float,
    destination_longitude: float,
    destination_latitude: float,
) -> dict[str, Any] | None:
    """估算两点之间的驾车距离和耗时。"""
    cache_key = (
        "map:route:"
        f"{origin_longitude:.6f},{origin_latitude:.6f}:"
        f"{destination_longitude:.6f},{destination_latitude:.6f}"
    )
    cached_value = get_cached_json(cache_key)
    if cached_value is not None:
        logger.info(
            "map route cache hit: origin=%s,%s destination=%s,%s",
            origin_longitude,
            origin_latitude,
            destination_longitude,
            destination_latitude,
        )
        return cached_value
    logger.info(
        "map route cache miss: origin=%s,%s destination=%s,%s",
        origin_longitude,
        origin_latitude,
        destination_longitude,
        destination_latitude,
    )

    payload = _request_amap(
        "/direction/driving",
        {
            "origin": f"{origin_longitude},{origin_latitude}",
            "destination": f"{destination_longitude},{destination_latitude}",
            "strategy": 0,
        },
    )

    route = payload.get("route", {})
    paths = route.get("paths", [])
    if not paths:
        return None

    first_path = paths[0]
    distance_meters = _parse_float(first_path.get("distance"))
    duration_seconds = _parse_float(first_path.get("duration"))

    result = {
        "distance_meters": distance_meters,
        "distance_km": round(distance_meters / 1000, 2) if distance_meters is not None else None,
        "duration_seconds": duration_seconds,
        "estimated_minutes": round(duration_seconds / 60) if duration_seconds is not None else None,
        "taxi_cost": _parse_float(route.get("taxi_cost")),
    }
    set_cached_json(cache_key, result, expire_seconds=REDIS_MAP_TTL_SECONDS)
    return result


def _pick_best_place(keyword: str, city: str | None = None) -> dict[str, Any] | None:
    """优先从 POI 搜索里选取第一条结果。"""
    results = search_places(keyword=keyword, city=city, page_size=1)
    if not results:
        return None
    return results[0]


def _enrich_spot(spot: SpotItem, city: str | None = None) -> bool:
    """补全单个景点的地址、经纬度和 POI 信息。"""
    place = _pick_best_place(spot.name, city=city)
    if place is None and spot.location:
        place = _pick_best_place(spot.location, city=city)

    if place is None:
        query_address = spot.address or spot.location or spot.name
        geocode = geocode_address(query_address, city=city)
        if geocode is None:
            return False
        spot.address = geocode.get("formatted_address") or spot.address
        spot.latitude = geocode.get("latitude")
        spot.longitude = geocode.get("longitude")
        return True

    spot.address = place.get("address") or spot.address
    spot.image_url = place.get("image_url") or spot.image_url
    spot.latitude = place.get("latitude")
    spot.longitude = place.get("longitude")
    spot.poi_id = place.get("poi_id") or spot.poi_id
    return True


def _guess_hotel_price(level: str | None, bucket: int) -> float:
    """根据酒店档次和桶值估算每晚价格。"""
    base = 200.0
    spread = 150.0
    if level and "豪华" in level:
        base, spread = 800.0, 500.0
    elif level and ("高档" in level or "高端" in level):
        base, spread = 450.0, 300.0
    elif level and "经济" in level:
        base, spread = 120.0, 80.0
    bucket_offset = (bucket % 7) * (spread / 7)
    return round(base + bucket_offset, 2)


def _adjust_hotel_price_by_travelers(price: float, travelers: int) -> float:
    """根据人数微调酒店价格（每人每晚大致分摊）。"""
    if travelers <= 1:
        return price
    if travelers == 2:
        return round(price * 1.05, 2)
    return round(price * (1.0 + 0.04 * (travelers - 1)), 2)


_HOTEL_TYPE_KEYWORDS = (
    "酒店", "宾馆", "民宿", "客栈", "旅馆", "度假", "山庄",
    "住宿", "青旅", "公寓", "旅社", "驿", "居",
)


def _is_hotel_poi(poi_name: str, poi_type: str) -> bool:
    """判断 POI 是否为住宿类结果。"""
    lower_name = poi_name.lower()
    lower_type = poi_type.lower()
    if any(kw in lower_name for kw in _HOTEL_TYPE_KEYWORDS):
        return True
    if any(kw in lower_type for kw in ("住宿", "酒店", "旅馆", "宾馆", "民宿")):
        return True
    return False


def search_hotels(
    city: str,
    hotel_level: str | None = None,
    travelers: int = 2,
    page_size: int = 5,
) -> list[dict[str, Any]]:
    """搜索当地真实酒店，返回名称、地址、预估价格。"""
    level = hotel_level or "舒适型"
    if "豪华" in level:
        search_queries = [
            f"{city} 五星级酒店",
            f"{city} 豪华度假酒店",
            f"{city} 高端度假酒店",
        ]
    elif "高档" in level or "高端" in level:
        search_queries = [
            f"{city} 四星级酒店",
            f"{city} 精品酒店",
            f"{city} 高档酒店",
        ]
    elif "经济" in level:
        search_queries = [
            f"{city} 经济型酒店",
            f"{city} 快捷酒店",
            f"{city} 民宿客栈",
        ]
    else:
        search_queries = [
            f"{city} 舒适型酒店",
            f"{city} 精品民宿",
            f"{city} 特色客栈",
        ]

    all_results: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for query in search_queries:
        if len(all_results) >= page_size:
            break
        try:
            results = search_places(keyword=query, city=city, page_size=page_size)
            for item in results:
                name = item.get("name") or ""
                if not name or name in seen_names:
                    continue
                if not _is_hotel_poi(name, item.get("type") or ""):
                    continue
                seen_names.add(name)
                bucket = _stable_bucket(name, 7)
                item["estimated_nightly_price"] = _adjust_hotel_price_by_travelers(
                    _guess_hotel_price(hotel_level, bucket), travelers
                )
                all_results.append(item)
        except Exception:
            continue

    return all_results[:page_size]


def _stable_bucket(text: str, modulo: int) -> int:
    if modulo <= 0:
        return 0
    return sum(ord(c) for c in text) % modulo


def _enrich_hotel(hotel: HotelItem, city: str | None = None) -> bool:
    """补全单个酒店的名称、地址、经纬度和预估价格。"""
    city_name = city or hotel.location or ""
    level = hotel.level or "舒适型"

    hotel_results = search_hotels(city=city_name, hotel_level=level, travelers=1, page_size=3)
    if hotel_results:
        best = hotel_results[0]
        hotel.name = best.get("name") or hotel.name
        hotel.address = best.get("address") or hotel.address
        hotel.latitude = best.get("latitude")
        hotel.longitude = best.get("longitude")
        if best.get("estimated_nightly_price"):
            hotel.estimated_cost = best["estimated_nightly_price"]
        return True

    place = _pick_best_place(f"{city_name} {level}酒店", city=city_name)
    if place is None and hotel.location:
        place = _pick_best_place(hotel.location, city=city)

    if place is None:
        query_address = hotel.address or hotel.location or hotel.name
        geocode = geocode_address(query_address, city=city)
        if geocode is None:
            return False
        hotel.address = geocode.get("formatted_address") or hotel.address
        hotel.latitude = geocode.get("latitude")
        hotel.longitude = geocode.get("longitude")
        return True

    hotel.address = place.get("address") or hotel.address
    hotel.latitude = place.get("latitude")
    hotel.longitude = place.get("longitude")
    bucket = _stable_bucket(place.get("name") or hotel.name, 7)
    hotel.estimated_cost = _guess_hotel_price(level, bucket)
    return True


def _geocode_place_text(place_text: str | None, city: str | None = None) -> dict[str, Any] | None:
    """把文本地点尽量解析成带经纬度的结果。"""
    if not place_text:
        return None

    place = _pick_best_place(place_text, city=city)
    if place is not None:
        return {
            "latitude": place.get("latitude"),
            "longitude": place.get("longitude"),
            "address": place.get("address"),
        }

    geocode = geocode_address(place_text, city=city)
    if geocode is not None:
        return {
            "latitude": geocode.get("latitude"),
            "longitude": geocode.get("longitude"),
            "address": geocode.get("formatted_address"),
        }
    return None


def _enrich_transport(transport: TransportItem, city: str | None = None) -> bool:
    """补全单段交通的距离和耗时信息。"""
    origin = _geocode_place_text(transport.from_place, city=city)
    destination = _geocode_place_text(transport.to_place, city=city)
    if not origin or not destination:
        return False

    if origin.get("latitude") is None or origin.get("longitude") is None:
        return False
    if destination.get("latitude") is None or destination.get("longitude") is None:
        return False

    route = estimate_route(
        origin_longitude=origin["longitude"],
        origin_latitude=origin["latitude"],
        destination_longitude=destination["longitude"],
        destination_latitude=destination["latitude"],
    )
    if route is None:
        return False

    transport.distance_km = route.get("distance_km")
    transport.estimated_minutes = route.get("estimated_minutes")
    if route.get("estimated_minutes") is not None and not transport.duration:
        transport.duration = f"{route['estimated_minutes']} 分钟"
    return True


_RESTAURANT_TYPE_KEYWORDS = (
    "餐厅", "饭店", "酒楼", "小吃", "面馆", "火锅", "烧烤",
    "料理", "美食", "饭馆", "食府", "大排档", "粥", "粉",
    "馆子", "食堂", "农家", "私房", "米线", "饵丝", "乳扇",
    "生皮", "砂锅", "酸辣", "烤鱼", "羊肉", "牛肉",
)


def _is_restaurant_poi(poi_name: str, poi_type: str) -> bool:
    """判断 POI 是否为餐饮类结果。"""
    lower_name = poi_name.lower()
    lower_type = poi_type.lower()
    if any(kw in lower_name for kw in _RESTAURANT_TYPE_KEYWORDS):
        return True
    if any(kw in lower_type for kw in ("餐饮", "餐厅", "美食", "小吃", "火锅", "烧烤", "料理")):
        return True
    return False


def _guess_meal_price(restaurant_name: str, restaurant_type: str, bucket: int) -> float:
    """根据餐厅名称和类型估算人均消费。"""
    name_lower = restaurant_name.lower()
    type_lower = (restaurant_type or "").lower()
    if any(kw in name_lower + type_lower for kw in ("小吃", "快餐", "面馆", "粉", "粥", "米线", "饵丝", "大排档")):
        base, spread = 25.0, 25.0
    elif any(kw in name_lower + type_lower for kw in ("火锅", "烧烤", "料理", "私房", "酒楼", "食府")):
        base, spread = 90.0, 60.0
    else:
        base, spread = 55.0, 40.0
    bucket_offset = (bucket % 7) * (spread / 7)
    return round(base + bucket_offset, 2)


def search_restaurants(
    city: str,
    dietary_preferences: list[str] | None = None,
    page_size: int = 5,
) -> list[dict[str, Any]]:
    """搜索当地真实餐厅，返回名称、地址、预估人均消费。"""
    prefs = dietary_preferences or []
    if any(p in ("美食", "吃货") for p in prefs):
        search_queries = [
            f"{city} 特色美食推荐",
            f"{city} 人气餐厅排行榜",
            f"{city} 必吃美食",
            f"{city} 网红餐厅",
        ]
    elif any(p in ("素食", "清淡") for p in prefs):
        search_queries = [
            f"{city} 素食餐厅",
            f"{city} 清淡养生餐厅",
            f"{city} 素菜馆",
        ]
    else:
        search_queries = [
            f"{city} 特色美食",
            f"{city} 本地人推荐餐厅",
            f"{city} 人气小吃",
            f"{city} 地道餐馆",
        ]

    all_results: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for query in search_queries:
        if len(all_results) >= page_size:
            break
        try:
            results = search_places(keyword=query, city=city, page_size=page_size, types="050000")
            for item in results:
                name = item.get("name") or ""
                if not name or name in seen_names:
                    continue
                if not _is_restaurant_poi(name, item.get("type") or ""):
                    continue
                seen_names.add(name)
                bucket = _stable_bucket(name, 7)
                item["estimated_per_person_cost"] = _guess_meal_price(name, item.get("type") or "", bucket)
                all_results.append(item)
        except Exception:
            continue

    return all_results[:page_size]


def _enrich_all_meals(itinerary: Itinerary, city: str, dietary_preferences: list[str] | None = None) -> int:
    """批量搜索真实餐厅并分配到各天，返回成功数。"""
    days_with_meal = [day for day in itinerary.days if day.meals]
    if not days_with_meal:
        return 0

    target_count = min(5, len(days_with_meal))
    restaurants = search_restaurants(city=city, dietary_preferences=dietary_preferences, page_size=target_count)
    if not restaurants:
        return 0

    enriched = 0
    for idx, day in enumerate(days_with_meal):
        if not day.meals:
            continue
        r = restaurants[idx % len(restaurants)]
        meal = day.meals[0]
        meal.name = r.get("name") or meal.name
        if r.get("address"):
            meal.notes = f"地址：{r['address']}" + (f"；{meal.notes}" if meal.notes else "")
        if r.get("estimated_per_person_cost"):
            meal.estimated_cost = r["estimated_per_person_cost"]
        enriched += 1
    return enriched


def _enrich_all_hotels(itinerary: Itinerary, city: str, travelers: int) -> int:
    """批量搜索真实酒店并分配到各天，返回成功数。"""
    days_with_hotel = [day for day in itinerary.days if day.hotel is not None]
    if not days_with_hotel:
        return 0

    hotel_level = days_with_hotel[0].hotel.level if days_with_hotel[0].hotel else None
    target_count = min(5, len(days_with_hotel))
    hotels = search_hotels(city=city, hotel_level=hotel_level, travelers=travelers, page_size=target_count)
    if not hotels:
        return 0

    enriched = 0
    for idx, day in enumerate(days_with_hotel):
        hotel_data = hotels[idx % len(hotels)]
        day.hotel.name = hotel_data.get("name") or day.hotel.name
        day.hotel.address = hotel_data.get("address") or day.hotel.address
        day.hotel.latitude = hotel_data.get("latitude")
        day.hotel.longitude = hotel_data.get("longitude")
        if hotel_data.get("estimated_nightly_price"):
            day.hotel.estimated_cost = hotel_data["estimated_nightly_price"]
        enriched += 1
    return enriched


def enrich_itinerary_with_map_data(
    itinerary: Itinerary,
    city: str | None = None,
    travelers: int = 2,
    dietary_preferences: list[str] | None = None,
) -> Itinerary:
    """使用高德服务补全 itinerary 里的地图字段。"""
    enriched_count = 0
    resolved_city = city or itinerary.destination

    for day in itinerary.days:
        for spot in day.spots:
            try:
                if _enrich_spot(spot, city=resolved_city):
                    enriched_count += 1
            except Exception:
                continue

        for transport in day.transport:
            try:
                if _enrich_transport(transport, city=resolved_city):
                    enriched_count += 1
            except Exception:
                continue

    try:
        enriched_count += _enrich_all_hotels(itinerary, resolved_city, travelers)
    except Exception:
        pass

    try:
        enriched_count += _enrich_all_meals(itinerary, resolved_city, dietary_preferences)
    except Exception:
        pass

    if enriched_count > 0:
        note = "已补充高德地图地址、坐标或路线估算信息。"
        if note not in itinerary.source_notes:
            itinerary.source_notes.append(note)

    return itinerary
