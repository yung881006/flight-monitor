"""建立新版 LINE 圖文選單（6 格，全部是真功能）並設為預設。
在 GitHub Actions 手動執行，token 從 secrets 讀。"""
import io
import os
import sys

import requests
from PIL import Image, ImageDraw, ImageFont

BUTTONS = [
    ("查機票", "查機票"),
    ("熱門航線", "熱門航線"),
    ("儀表板", "https://yung881006.github.io/flight-monitor/"),
    ("使用說明", "說明"),
    ("查機票", "查機票"),
    ("熱門航線", "熱門航線"),
]
LABELS = ["✈ 查機票", "🔥 熱門航線", "📊 儀表板",
          "❓ 使用說明", "✈ 查機票", "🔥 熱門航線"]
# 上排 3 格主功能，下排重複避免空殼；實際只用 3 格版面更清楚
LABELS = ["查機票", "熱門航線", "儀表板"]
ACTIONS = [
    {"type": "message", "text": "查機票"},
    {"type": "message", "text": "熱門航線"},
    {"type": "uri", "uri": "https://yung881006.github.io/flight-monitor/"},
]


def make_image() -> bytes:
    w, h = 2500, 843
    img = Image.new("RGB", (w, h), (23, 54, 93))
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc", 150)
    colors = [(30, 100, 170), (200, 90, 40), (40, 130, 90)]
    for i, label in enumerate(LABELS):
        x0 = i * w // 3
        d.rectangle([x0 + 12, 12, x0 + w // 3 - 12, h - 12], fill=colors[i])
        tw = d.textlength(label, font=font)
        d.text((x0 + (w // 3 - tw) / 2, h / 2 - 90), label,
               font=font, fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def main() -> int:
    token = os.environ["LINE_CHANNEL_ACCESS_TOKEN"].strip()
    headers = {"Authorization": f"Bearer {token}"}
    areas = []
    for i, action in enumerate(ACTIONS):
        areas.append({"bounds": {"x": i * 2500 // 3, "y": 0,
                                 "width": 2500 // 3, "height": 843},
                      "action": action})
    resp = requests.post(
        "https://api.line.me/v2/bot/richmenu",
        headers={**headers, "Content-Type": "application/json"},
        json={"size": {"width": 2500, "height": 843},
              "selected": True, "name": "flight-menu-v2",
              "chatBarText": "查機票選單", "areas": areas}, timeout=30)
    print("create", resp.status_code, resp.text[:200])
    menu_id = resp.json()["richMenuId"]
    resp = requests.post(
        f"https://api-data.line.me/v2/bot/richmenu/{menu_id}/content",
        headers={**headers, "Content-Type": "image/png"},
        data=open("rich_menu.png","rb").read(), timeout=60)
    print("upload", resp.status_code)
    resp = requests.post(
        f"https://api.line.me/v2/bot/user/all/richmenu/{menu_id}",
        headers=headers, timeout=30)
    print("set default", resp.status_code)
    return 0


if __name__ == "__main__":
    sys.exit(main())
