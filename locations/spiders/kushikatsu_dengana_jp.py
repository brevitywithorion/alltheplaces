from typing import Iterable

from scrapy.http import Response

from locations.categories import Categories, apply_category
from locations.items import Feature
from locations.storefinders.canly import CanlySpider


class KushikatsuDenganaJPSpider(CanlySpider):
    name = "kushikatsu_dengana_jp"
    item_attributes = {"brand_wikidata": "Q95556503"}
    api_endpoint = "https://api.site.can-ly.com/v2/directories/167/shops/search"

    def post_process_item(self, item: Feature, response: Response, feature: dict) -> Iterable[Feature]:
        if feature["openStatus"] != "IS_ALREADY_OPEN":
            return
        # "串かつ でんがな" and the "串かつとお酒 でんがな" format
        brand = feature["brand"]["name"]
        item["brand"] = item["name"] = brand.replace(" ", "")
        item["branch"] = feature["nameKanji"].removeprefix(brand).strip().removesuffix("店")
        item["website"] = f"https://stores.dengana.jp/detail/{feature['storeCode']}/"
        apply_category(Categories.PUB, item)
        yield item
