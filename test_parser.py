import unittest

from parser.models import FeedOffer
from parser.parser import format_deal_message, parse_feed


class ParserTests(unittest.TestCase):
    def test_html_in_title_is_escaped(self) -> None:
        offer = FeedOffer(
            external_id="Shop:1",
            shop_name="Shop",
            title="<b>TV</b>",
            category="TV",
            url="https://example.com/1",
            image_url=None,
            price=700,
            in_stock=True,
        )

        message = format_deal_message(offer, median_price=1000)

        self.assertIn("&lt;b&gt;TV&lt;/b&gt;", message)
        self.assertNotIn("<b>TV</b>", message)

    def test_parser_requires_offer_id_title_and_url(self) -> None:
        xml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <shop><offers>
          <offer id="1"><name>Valid</name><price>100</price><url>https://example.com/1</url></offer>
          <offer><name>Missing ID</name><price>90</price><url>https://example.com/2</url></offer>
          <offer id="3"><name>Missing URL</name><price>80</price></offer>
        </offers></shop>
        """

        offers = parse_feed(xml, "Shop")

        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0].external_id, "Shop:1")
        self.assertEqual(offers[0].title, "Valid")


if __name__ == "__main__":
    unittest.main()
