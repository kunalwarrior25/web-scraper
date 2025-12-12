import random
import requests
from bs4 import BeautifulSoup
import urllib.parse


def user_agent():
    ua_list = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:125.0) Gecko/20100101 Firefox/125.0",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/555.1.15 (KHTML, like Gecko) Version/17.4 Safari/555.1.15",
        "Mozilla/5.0 (Linux; Android 10; SM-G973F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
    ]
    return random.choice(ua_list)


def fetch_page(url):
    headers = {
        "User-Agent": user_agent(),
        "Accept-Language": "en-IN,en;q=0.9"
    }
    response = requests.get(url, headers=headers, timeout=20)
    response.raise_for_status()
    return response.text


def parse_html(html):
    soup = BeautifulSoup(html, "html.parser")
    products = []

    items = soup.find_all("div", {"data-component-type": "s-search-result"})

    for item in items:
        try:
            # --- Image ---
            img_tag = item.find("img", class_="s-image") 
            img = img_tag.get("src") if img_tag else "N/A"

            # --- Title ---
            title_tag = item.find("h2", class_="a-size-base-plus a-spacing-none a-color-base a-text-normal")
            title = title_tag.get_text(strip=True) if title_tag else "N/A"

            # --- Product URL ---
            product_tag = item.find("a", class_="a-link-normal s-line-clamp-4 s-link-style a-text-normal")
            product_url = urllib.parse.urljoin('https://www.amazon.in', product_tag.get('href')) if product_tag else "N/A"

            # --- Discount Price ---
            discount_tag = item.find('span', class_='a-price')
            symbol = discount_tag.find("span", class_="a-price-symbol") if discount_tag else None
            value = discount_tag.find("span", class_="a-price-whole") if discount_tag else None
            discount_price = f"{symbol.get_text(strip=True)}{value.get_text(strip=True)}" if symbol and value else "N/A"

            # --- Original Price ---
            original_tag = item.find("div", class_="a-section aok-inline-block")
            original_symbol_tag = original_tag.find("span", class_="a-size-base a-color-secondary") if original_tag else None
            original_value_tag = original_tag.find("span", class_="a-offscreen") if original_tag else None
            original_price = f"{original_symbol_tag.get_text(strip=True)}{original_value_tag.get_text(strip=True)}" if original_symbol_tag and original_value_tag else "N/A"

            products.append({
                "title": title,
                "image": img,
                "discount_price": discount_price,
                "original_price": original_price,
                "product_url": product_url
            })

        except:
            # Continue to the next item if any element is missing
            continue

    for i in products:
        print(i)
    return products