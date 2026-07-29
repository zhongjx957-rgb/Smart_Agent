"""
Weather 工具

职责：定义 Weather 的 Schema + 实现 weather_handler 具体逻辑。
"""
import random
from typing import Any, Dict

from Tools.tools_manager import Tool, ToolRegistry


# ── Schema ────────────────────────────────────────────────────────────────────

WEATHER_SCHEMA = {
    "type": "object",
    "properties": {
        "city": {
            "type": "string",
            "description": "城市名称，如「北京」「上海」「Tokyo」「New York」",
        },
        "date": {
            "type": "string",
            "description": "查询日期，格式 YYYY-MM-DD，如「2026-07-28」",
        },
        "units": {
            "type": "string",
            "description": "温度单位",
            "enum": ["celsius", "fahrenheit"],
        },
    },
    "required": ["city", "date", "units"],
}


# ── Handler ───────────────────────────────────────────────────────────────────


def weather_handler(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Weather 工具处理函数（模拟）。

    根据城市名和日期模拟返回天气数据。
    真实场景中应接入第三方天气 API（如 OpenWeatherMap 等）。
    """
    city = params["city"]
    date = params["date"]
    units = params["units"]

    # 模拟天气数据（基于城市名 hash 生成稳定结果，同城同日返回相同数据）
    seed = hash(f"{city}:{date}") & 0x7FFFFFFF
    rng = random.Random(seed)

    temp_map = {
        "celsius": round(rng.uniform(-5, 40), 1),
        "fahrenheit": round(rng.uniform(23, 104), 1),
    }
    conditions = [
        "晴", "多云", "阴", "小雨", "中雨", "大雨", "雷阵雨",
        "小雪", "中雪", "大雪", "雾", "霾", "大风",
    ]
    humidity = rng.randint(20, 99)
    wind_speed = round(rng.uniform(0, 30), 1)

    temp = temp_map[units]
    condition = rng.choice(conditions)
    unit_label = "°C" if units == "celsius" else "°F"

    return {
        "city": city,
        "date": date,
        "temperature": f"{temp}{unit_label}",
        "condition": condition,
        "humidity": f"{humidity}%",
        "wind_speed": f"{wind_speed} km/h",
        "units": units,
    }


# ── 工厂函数 ──────────────────────────────────────────────────────────────────


def create_weather_tool() -> Tool:
    """创建 Weather 工具实例。"""
    return Tool(
        name="weather",
        description=(
            "查询指定城市在指定日期的天气预报，支持摄氏度和华氏度。"
            "注意：日期格式必须为 YYYY-MM-DD（例如 2026-07-28）。"
            "今天是 2026-07-28，如果用户说「今天」则传入此日期。"
            "units 参数必须明确指定为 celsius（摄氏度）或 fahrenheit（华氏度）。"
        ),
        handler=weather_handler,
        parameters=WEATHER_SCHEMA,
    )


def register_weather(registry: ToolRegistry) -> None:
    """将 Weather 工具注册到指定的 ToolRegistry。"""
    tool = create_weather_tool()
    registry.register(tool)
