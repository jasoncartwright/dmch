#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Mail Comment Headlines (dmch)
Fetches the Daily Mail homepage and replaces headlines with top comments.
"""

import logging
import re
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from urllib.parse import urljoin
from urllib.request import Request, urlopen
from bs4 import BeautifulSoup, NavigableString

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# Constants
USER_AGENT = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.13; rv:61.0) Gecko/20100101 Firefox/61.0'
DM_HP_URL = "https://www.dailymail.co.uk/home/index.html"
DM_COMMENT_URL = "https://secured.dailymail.co.uk/reader-comments/p/asset/readcomments/%s?max=1&sort=voteRating&order=desc&rcCache=shout"
COMMENT_WORKERS = 6
COMMENT_TIMEOUT = 10
# Fail rather than publish the ordinary homepage if fewer articles than this get a comment
MIN_UPDATED_RATIO = 0.25


def fetch_url(url, headers=None, timeout=30):
    """Fetch a URL and return the content."""
    if headers is None:
        headers = {'User-Agent': USER_AGENT}
    
    try:
        req = Request(url, headers=headers)
        with urlopen(req, timeout=timeout) as response:
            return response.read(), response.status
    except (OSError, HTTPException) as e:  # URLError, HTTPError and timeouts are all OSErrors
        logging.error(f"Error fetching {url}: {e}")
        return None, None


def fetch_top_comment(article_id):
    """Return the text of an article's top-rated comment, or None if there isn't one."""
    headers = {
        'User-Agent': USER_AGENT,
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'X-Requested-With': 'XMLHttpRequest'
    }
    content, status = fetch_url(DM_COMMENT_URL % article_id, headers=headers, timeout=COMMENT_TIMEOUT)
    if status != 200 or not content:
        return None
    
    try:
        message = json.loads(content)["payload"]["page"][0]["message"]
    except (KeyError, IndexError, TypeError, ValueError) as e:
        logging.debug(f"No comment found for article {article_id}: {e!r}")
        return None
    
    if not isinstance(message, str) or not message.strip():
        return None
    return message


def replace_headlines(links, comment):
    """Replace an article's headlines with a comment, keeping images. Returns True if any changed."""
    headline_replaced = False
    carousel_replaced = False
    for link in links:
        if link.find('img') is None:
            # Only the first text-only link is the headline; later ones are teasers
            if not headline_replaced:
                link.clear()
                link.append(NavigableString(comment))
                headline_replaced = True
            continue
        
        # Images and headlines can share a link: <strong> in ul.link-bogr2,
        # or a description <div> in carousel slides
        strong_tag = link.find('strong')
        if strong_tag:
            strong_tag.clear()
            strong_tag.append(NavigableString(comment))
            headline_replaced = True
            continue
        slide_text = link.find(class_="img-gallery-slide-item-desc")
        if slide_text:
            slide_text.clear()
            slide_text.append(NavigableString(comment))
            carousel_replaced = True
    return headline_replaced or carousel_replaced


def make_static(soup):
    """Remove scripts and other active content, which would otherwise rewrite the page."""
    for element in soup.find_all(["script", "noscript", "iframe"]):
        element.decompose()
    for element in soup.find_all(True):
        for attr in [name for name in element.attrs if name.lower().startswith("on")]:
            del element[attr]
    # Without scripts, connections opened early to ad networks are never used
    for element in soup.find_all("link", rel=["preconnect", "dns-prefetch"]):
        element.unwrap()  # html.parser nests content inside unclosed <link> tags


def make_urls_absolute(soup):
    """Point relative URLs at the Daily Mail rather than at wherever this page is hosted."""
    for attr in ("href", "src", "action"):
        for element in soup.find_all(attrs={attr: True}):
            # In-page anchors still work as they are
            if not element[attr].startswith("#"):
                try:
                    element[attr] = urljoin(DM_HP_URL, element[attr])
                except ValueError:
                    logging.warning(f"Leaving malformed URL as it is: {element[attr]}")


def main():
    """Main function to crawl Daily Mail and generate index.html"""
    
    article_id_regex = r"article-(\d+)"
    article_href_pattern = re.compile(r'/[^/]+/article-\d+/')
    
    # Fetch the Daily Mail homepage
    logging.info(f"Fetching Daily Mail homepage: {DM_HP_URL}")
    dm_hp_content, status_code = fetch_url(DM_HP_URL)
    
    if status_code != 200 or dm_hp_content is None:
        logging.error(f"Failed to fetch homepage. Status: {status_code}")
        sys.exit(1)
    
    logging.info(f"Got DM homepage {len(dm_hp_content)} bytes")
    
    # Parse the homepage
    dm_hp_content_soup = BeautifulSoup(dm_hp_content, 'html.parser')
    
    # Find all article links by href pattern, not just those with itemprop="url"
    article_re = re.compile(article_id_regex)
    all_links = dm_hp_content_soup.find_all("a", href=article_href_pattern)
    
    # Group links by article ID
    articles_dict = {}
    for link in all_links:
        matches = article_re.findall(link["href"])
        if not matches:
            continue
        article_id = matches[0]
        if article_id not in articles_dict:
            articles_dict[article_id] = []
        articles_dict[article_id].append(link)
    
    logging.info(f"Found {len(articles_dict)} unique articles")
    
    # Fetch the top comments in parallel, then replace the headlines
    with ThreadPoolExecutor(max_workers=COMMENT_WORKERS) as executor:
        comments = list(executor.map(fetch_top_comment, articles_dict))
    
    updated_count = 0
    for (article_id, links), comment in zip(articles_dict.items(), comments):
        if comment is None:
            logging.info(f"Article {article_id}: no comment")
        elif replace_headlines(links, comment):
            updated_count += 1
            logging.info(f"Article {article_id}: headline updated")
        else:
            logging.info(f"Article {article_id}: no headline to replace")
    
    logging.info(f"Updated headlines for {updated_count}/{len(articles_dict)} articles")
    if not articles_dict or updated_count < len(articles_dict) * MIN_UPDATED_RATIO:
        logging.error("Too few headlines were replaced, so index.html has not been written")
        sys.exit(1)
    
    make_static(dm_hp_content_soup)
    make_urls_absolute(dm_hp_content_soup)
    
    # Inject CSS to hide ad-slot elements
    head_tag = dm_hp_content_soup.find('head')
    if head_tag:
        # Create a new style tag with CSS to hide ad-slot elements
        style_tag = dm_hp_content_soup.new_tag('style')
        style_tag.string = 'ad-slot { display: none !important; }'
        head_tag.append(style_tag)
        logging.info("Injected CSS to hide ad-slot elements")
    
    # Remove billboard-container elements
    billboard_containers = dm_hp_content_soup.find_all(class_="billboard-container")
    billboard_count = len(billboard_containers)
    for element in billboard_containers:
        element.decompose()
    if billboard_count > 0:
        logging.info(f"Removed {billboard_count} billboard-container elements")
    
    # Count ad-slot elements (now hidden by CSS instead of removed)
    ad_slots = dm_hp_content_soup.find_all("ad-slot")
    ad_slot_count = len(ad_slots)
    if ad_slot_count > 0:
        logging.info(f"Found {ad_slot_count} ad-slot elements (hidden by CSS)")
    
    # Convert back to string and fix URLs
    hp_str = str(dm_hp_content_soup)
    hp_str = hp_str.replace("http://scripts.dailymail.co.uk", "https://scripts.dailymail.co.uk")
    hp_str = hp_str.replace("http://i.dailymail.co.uk", "https://i.dailymail.co.uk")
    
    # Write to index.html
    output_file = "index.html"
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(hp_str)
    
    logging.info(f"Successfully wrote output to {output_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
