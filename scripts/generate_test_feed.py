from pathlib import Path
from xml.sax.saxutils import escape


def generate_feed(output: Path) -> None:
    offers = [
        (
            "test-1",
            "Тестові навушники",
            "700",
            "https://example.com/headphones",
            "https://example.com/headphones.jpg",
            "1",
        ),
        (
            "test-2",
            "Тестовий рюкзак",
            "1200",
            "https://example.com/backpack",
            "https://example.com/backpack.jpg",
            "2",
        ),
    ]

    output.parent.mkdir(parents=True, exist_ok=True)
    content = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<yml_catalog date="2026-12-04 12:00">',
        "  <shop>",
        "    <name>Test Shop</name>",
        "    <categories>",
        '      <category id="1">Навушники</category>',
        '      <category id="2">Рюкзаки</category>',
        "    </categories>",
        "    <offers>",
    ]

    for offer_id, title, price, url, picture, category_id in offers:
        content.extend(
            [
                f'      <offer id="{escape(offer_id)}" available="true">',
                f"        <name>{escape(title)}</name>",
                f"        <price>{escape(price)}</price>",
                f"        <url>{escape(url)}</url>",
                f"        <picture>{escape(picture)}</picture>",
                f"        <categoryId>{category_id}</categoryId>",
                "      </offer>",
            ]
        )

    content.extend(["    </offers>", "  </shop>", "</yml_catalog>"])
    output.write_text("\n".join(content), encoding="utf-8")


if __name__ == "__main__":
    target = Path(__file__).resolve().parent.parent / "test_feed.xml"
    generate_feed(target)
    print(f"Generated test feed: {target}")
    print("Serve it locally with:")
    print("  python -m http.server 8080")
    print("Then set FEED_URLS=http://127.0.0.1:8080/test_feed.xml")
