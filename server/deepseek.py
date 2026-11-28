import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import HTTPException


def generate_assignments(demands, candidates):
    key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not key:
        raise HTTPException(503, "请在服务器配置 DEEPSEEK_API_KEY")
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
    payload = {
        "model": model,
        "thinking": {"type": "disabled"},
        "stream": False,
        "response_format": {"type": "json_object"},
        "max_tokens": 2048,
        "messages": [
            {
                "role": "system",
                "content": (
                    '你负责校车调度。返回 JSON {"assignments": [{"tripId": "...", '
                    '"vehicleId": "...", "driverId": "..."}]}。候选清单中的车辆和司机是固定配对。'
                    "仅使用注册的 ID，车辆座位数须覆盖车次所需座位数。每辆车、每位司机、"
                    "每个车次在此批次最多使用一次。优先覆盖更多已预约乘客，再优先较早发车，"
                    "然后减少闲置座位。无法分配时可省略相应车次。"
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {"demands": demands, "candidates": candidates}, ensure_ascii=False
                ),
            },
        ],
    }
    request = Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=40) as response:
            choice = json.load(response)["choices"][0]
        if choice["finish_reason"] != "stop":
            raise ValueError("Incomplete response")
        assignments = json.loads(choice["message"]["content"])["assignments"]
        if not isinstance(assignments, list) or not all(
            isinstance(item, dict)
            and all(isinstance(item.get(field), str) for field in ("tripId", "vehicleId", "driverId"))
            for item in assignments
        ):
            raise ValueError("Invalid assignments")
        return assignments
    except HTTPError as error:
        raise HTTPException(502, f"DeepSeek 请求失败（HTTP {error.code}）") from error
    except (URLError, TimeoutError) as error:
        raise HTTPException(502, "暂时无法连接 DeepSeek，请稍后重试") from error
    except (ValueError, KeyError, TypeError, IndexError) as error:
        raise HTTPException(502, "DeepSeek 返回的调度方案格式有误，请重新生成") from error
