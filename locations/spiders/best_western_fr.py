from typing import Iterable

from scrapy.http import Response
from scrapy.spiders import SitemapSpider

from locations.categories import Categories, apply_category
from locations.items import Feature
from locations.spiders.best_western import BestWesternSpider
from locations.structured_data_spider import StructuredDataSpider
from locations.user_agents import BROWSER_DEFAULT

BRAND_WIKIDATA = {name: wikidata for name, wikidata in BestWesternSpider.BRANDS_MAPPING.values()}


class BestWesternFRSpider(SitemapSpider, StructuredDataSpider):
    """
    The best_western spider finds very few hotels in France, but bestwestern.fr
    lists them all. Its sitemap covers hotels worldwide; French hotels have
    codes starting with 93.
    """

    name = "best_western_fr"
    item_attributes = {"brand": "Best Western", "brand_wikidata": "Q830334"}
    sitemap_urls = ["https://www.bestwestern.fr/sitemaphotels.xml"]
    sitemap_rules = [(r"/fr/hotel-[-\w]+-93\d{3}$", "parse_sd")]
    wanted_types = ["Hotel"]
    custom_settings = {"USER_AGENT": BROWSER_DEFAULT}

    def post_process_item(self, item: Feature, response: Response, ld_data: dict, **kwargs) -> Iterable[Feature]:
        item["ref"] = response.url.rsplit("-", 1)[1]
        # Brand-wide social accounts, not per hotel
        item.pop("twitter", None)
        item.pop("facebook", None)
        if brand := ld_data.get("brand"):
            item["brand"] = brand
            item["brand_wikidata"] = BRAND_WIKIDATA.get(brand)
        apply_category(Categories.HOTEL, item)
        yield item
