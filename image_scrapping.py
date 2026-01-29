"""
Forestry Images Web Scraper Module - FIXED VERSION
"""

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from bs4 import BeautifulSoup
import time
import logging
from typing import List, Dict
from contextlib import contextmanager
import requests
import os
import re
import pandas as pd
import json

# Update config for Forestry Images
FORESTRY_IMAGES_URL = 'https://www.forestryimages.org/search?q=+maple+Anthracnose'
SCROLL_PAUSE_TIME = 2  # Increased for better loading
SCROLL_STEP = 300
MAX_SCROLL_ATTEMPTS = 10  # Increased
EXPLICIT_WAIT_TIMEOUT = 30

# Chrome options for Forestry Images - REMOVE headless to see what's happening
CHROME_OPTIONS = [
    # '--headless',  # REMOVED for debugging
    '--no-sandbox',
    '--disable-dev-shm-usage',
    # '--disable-gpu',
    '--window-size=1920,1080',
    '--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
]

CHROME_EXPERIMENTAL_OPTIONS = {
    'excludeSwitches': ['enable-logging'],
    'prefs': {
        'profile.default_content_setting_values.images': 1,  # Changed to 1 to load images
        'profile.default_content_setting_values.javascript': 1,
    }
}

logger = logging.getLogger(__name__)


@contextmanager
def get_chrome_driver(debug_mode=False):
    """
    Context manager for Chrome WebDriver.
    
    Args:
        debug_mode: If True, run with visible browser
    """
    options = Options()
    
    # Add command line options
    for option in CHROME_OPTIONS:
        options.add_argument(option)
    
    # If not in debug mode, add headless back
    if not debug_mode:
        options.add_argument('--headless')
    
    # Add experimental options
    for key, value in CHROME_EXPERIMENTAL_OPTIONS.items():
        options.add_experimental_option(key, value)
    
    driver = None
    try:
        driver = webdriver.Chrome(options=options)
        driver.implicitly_wait(10)  # Increased
        logger.info(f"Chrome WebDriver initialized (debug_mode={debug_mode})")
        yield driver
    except Exception as e:
        logger.error(f"Error initializing WebDriver: {e}")
        raise
    finally:
        if driver:
            driver.quit()
            logger.info("Browser closed successfully")


def scroll_and_wait_for_images(driver: webdriver.Chrome) -> None:
    """
    Better scrolling that waits for images to load.
    """
    logger.info("Starting enhanced scrolling...")
    
    # First, wait for any image to appear
    try:
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.TAG_NAME, "img"))
        )
        logger.info("Initial images detected")
    except TimeoutException:
        logger.warning("No images found initially")
    
    last_height = driver.execute_script("return document.body.scrollHeight")
    scroll_attempts = 0
    
    while scroll_attempts < MAX_SCROLL_ATTEMPTS:
        # Scroll a bit
        scroll_position = driver.execute_script("return window.pageYOffset")
        driver.execute_script(f"window.scrollTo(0, {scroll_position + 800});")
        
        # Wait for new content
        time.sleep(SCROLL_PAUSE_TIME)
        
        # Check for new images
        images = driver.find_elements(By.TAG_NAME, "img")
        logger.info(f"Found {len(images)} images after scroll {scroll_attempts + 1}")
        
        # Check if page height increased
        new_height = driver.execute_script("return document.body.scrollHeight")
        if new_height == last_height:
            logger.info("No more content to load")
            break
        
        last_height = new_height
        scroll_attempts += 1
    
    # Final scroll to top
    driver.execute_script("window.scrollTo(0, 0);")
    time.sleep(1)


def save_page_screenshot(driver: webdriver.Chrome, filename: str = "page_screenshot.png") -> None:
    """
    Save screenshot for debugging.
    """
    try:
        driver.save_screenshot(filename)
        logger.info(f"Screenshot saved: {filename}")
    except Exception as e:
        logger.warning(f"Could not save screenshot: {e}")


def save_page_html(driver: webdriver.Chrome, filename: str = "page_content.html") -> None:
    """
    Save page HTML for debugging.
    """
    try:
        html = driver.page_source
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(html)
        logger.info(f"HTML saved: {filename}")
    except Exception as e:
        logger.warning(f"Could not save HTML: {e}")


def parse_image_data_enhanced(soup: BeautifulSoup) -> List[Dict[str, str]]:
    """
    Enhanced parsing with multiple strategies.
    """
    image_data = []
    
    logger.info("Trying multiple parsing strategies...")
    
    # STRATEGY 1: Look for the exact container structure
    logger.info("Strategy 1: Looking for exact container structure...")
    containers = soup.find_all('div', {
        'class': 'bg-white dark:bg-neutral-900 border border-gray-300 dark:border-neutral-600 mx-auto shadow cursor-pointer'
    })
    
    if containers:
        logger.info(f"Found {len(containers)} containers with exact structure")
        for container in containers:
            data = extract_from_container(container)
            if data:
                image_data.append(data)
    
    # STRATEGY 2: Look for parent containers
    if not image_data:
        logger.info("Strategy 2: Looking for parent containers...")
        parent_containers = soup.find_all('div', class_='group overflow-auto')
        logger.info(f"Found {len(parent_containers)} parent containers")
        
        for container in parent_containers:
            # Look for image container inside
            img_container = container.find('div', {
                'class': 'bg-white dark:bg-neutral-900 border border-gray-300 dark:border-neutral-600 mx-auto shadow cursor-pointer'
            })
            if img_container:
                data = extract_from_container(img_container)
                if data:
                    image_data.append(data)
    
    # STRATEGY 3: Direct image tags
    if not image_data:
        logger.info("Strategy 3: Looking for direct image tags...")
        img_tags = soup.find_all('img', src=re.compile(r'bugwoodcloud\.org/images/384x256/\d+\.jpg'))
        logger.info(f"Found {len(img_tags)} direct image tags")
        
        for i, img in enumerate(img_tags):
            img_url = img.get('src')
            alt_text = img.get('alt', '')
            
            # Get image ID
            if 'Image: ' in alt_text:
                image_id = alt_text.replace('Image: ', '')
            else:
                match = re.search(r'/(\d+)\.jpg$', img_url)
                image_id = match.group(1) if match else f'image_{i}'
            
            image_data.append({
                'image_id': image_id,
                'url': img_url,
                'alt_text': alt_text,
                'disease': '',
                'pathogen': '',
                'type': '',
                'photographer': '',
                'source': 'direct_img_tag'
            })
    
    # STRATEGY 4: Look for any div with img inside
    if len(image_data) < 10:  # If we found very few images
        logger.info("Strategy 4: Looking for any div containing images...")
        all_divs = soup.find_all('div')
        img_containers = []
        
        for div in all_divs:
            img = div.find('img', src=re.compile(r'bugwoodcloud\.org'))
            if img:
                img_containers.append(div)
        
        logger.info(f"Found {len(img_containers)} divs containing images")
        
        for container in img_containers:
            img = container.find('img')
            if img:
                img_url = img.get('src')
                alt_text = img.get('alt', '')
                
                if 'Image: ' in alt_text:
                    image_id = alt_text.replace('Image: ', '')
                else:
                    match = re.search(r'/(\d+)\.jpg$', img_url)
                    image_id = match.group(1) if match else 'unknown'
                
                # Try to extract metadata
                metadata = extract_metadata_from_div(container)
                
                image_data.append({
                    'image_id': image_id,
                    'url': img_url,
                    'alt_text': alt_text,
                    'disease': metadata.get('disease', ''),
                    'pathogen': metadata.get('pathogen', ''),
                    'type': metadata.get('type', ''),
                    'photographer': metadata.get('photographer', ''),
                    'source': 'div_with_img'
                })
    
    logger.info(f"Total images parsed: {len(image_data)}")
    return image_data


def extract_from_container(container) -> Dict[str, str]:
    """
    Extract data from a single container.
    """
    try:
        # Find image tag
        img_tag = container.find('img')
        if not img_tag:
            return None
        
        img_url = img_tag.get('src')
        alt_text = img_tag.get('alt', '')
        
        # Validate URL
        if not img_url or 'bugwoodcloud.org' not in img_url:
            return None
        
        # Get image ID
        if 'Image: ' in alt_text:
            image_id = alt_text.replace('Image: ', '')
        else:
            match = re.search(r'/(\d+)\.jpg$', img_url)
            image_id = match.group(1) if match else 'unknown'
        
        # Extract metadata
        metadata = extract_metadata_from_div(container)
        
        return {
            'image_id': image_id,
            'url': img_url,
            'alt_text': alt_text,
            'disease': metadata.get('disease', ''),
            'pathogen': metadata.get('pathogen', ''),
            'type': metadata.get('type', ''),
            'photographer': metadata.get('photographer', ''),
            'source': 'container'
        }
        
    except Exception as e:
        logger.warning(f"Error extracting from container: {e}")
        return None


def extract_metadata_from_div(div_element) -> Dict[str, str]:
    """
    Extract metadata from any div element.
    """
    metadata = {}
    
    # Look for text-center div
    text_div = div_element.find('div', class_='text-center')
    if not text_div:
        # Try to find any text content
        text_div = div_element
    
    # Get all text
    all_text = text_div.get_text('\n', strip=True)
    
    # Try to parse structured data
    paragraphs = text_div.find_all('p')
    
    if paragraphs:
        if len(paragraphs) >= 1:
            text = paragraphs[0].get_text(strip=True)
            if text.isdigit():  # Likely image ID
                metadata['image_id_text'] = text
        
        if len(paragraphs) >= 2:
            metadata['disease'] = paragraphs[1].get_text(strip=True)
        
        if len(paragraphs) >= 3:
            metadata['pathogen'] = paragraphs[2].get_text(strip=True)
            # Clean up <em> tags
            if '<em>' in str(paragraphs[2]):
                metadata['pathogen'] = paragraphs[2].get_text(strip=True)
        
        if len(paragraphs) >= 4:
            metadata['type'] = paragraphs[3].get_text(strip=True)
        
        if len(paragraphs) >= 5:
            metadata['photographer'] = paragraphs[4].get_text(strip=True)
    else:
        # Try to extract from plain text
        lines = all_text.split('\n')
        if lines:
            for line in lines:
                if 'anthracnose' in line.lower():
                    metadata['disease'] = line.strip()
                elif 'Photo by' in line:
                    metadata['photographer'] = line.replace('Photo by', '').strip()
                elif 'Symptoms' in line or 'Sign' in line:
                    metadata['type'] = line.strip()
    
    return metadata


def download_image_files(image_data: List[Dict[str, str]], download_folder: str = "forestry_images") -> int:
    """
    Download images with improved error handling.
    """
    if not os.path.exists(download_folder):
        os.makedirs(download_folder)
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept': 'image/webp,image/apng,image/*,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.9',
        'Referer': 'https://www.forestryimages.org/'
    }
    
    downloaded_count = 0
    failed_urls = []
    
    for i, img_info in enumerate(image_data, 1):
        img_url = img_info['url']
        image_id = img_info['image_id']
        
        if not img_url:
            logger.warning(f"[{i}] No URL for image {image_id}")
            continue
        
        try:
            logger.info(f"[{i}/{len(image_data)}] Downloading: {image_id}")
            logger.debug(f"URL: {img_url}")
            
            response = requests.get(img_url, headers=headers, timeout=30, stream=True)
            
            if response.status_code == 200:
                # Clean filename
                safe_id = re.sub(r'[^\w\-_]', '_', str(image_id))
                filename = f"{safe_id}.jpg"
                filepath = os.path.join(download_folder, filename)
                
                # Check if it's actually an image
                content_type = response.headers.get('content-type', '')
                if 'image' not in content_type:
                    logger.warning(f"  Not an image: {content_type}")
                    failed_urls.append((img_url, "Not an image"))
                    continue
                
                # Save image
                with open(filepath, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                
                # Save metadata
                metadata_file = os.path.join(download_folder, f"{safe_id}_info.txt")
                with open(metadata_file, 'w', encoding='utf-8') as f:
                    for key, value in img_info.items():
                        if value:
                            f.write(f"{key}: {value}\n")
                
                downloaded_count += 1
                logger.info(f"  ✓ Saved: {filename} ({response.headers.get('content-length', 'unknown')} bytes)")
                
                # Small delay
                time.sleep(0.3)
                
            else:
                logger.warning(f"  ✗ Failed: HTTP {response.status_code}")
                failed_urls.append((img_url, f"HTTP {response.status_code}"))
                
        except Exception as e:
            logger.error(f"  ✗ Error: {str(e)}")
            failed_urls.append((img_url, str(e)))
    
    # Log failed downloads
    if failed_urls:
        logger.warning(f"{len(failed_urls)} images failed to download")
        with open(os.path.join(download_folder, "failed_downloads.txt"), 'w') as f:
            for url, reason in failed_urls:
                f.write(f"{url} - {reason}\n")
    
    return downloaded_count


def scrape_forestry_images_enhanced(should_download: bool = True, debug_mode: bool = False) -> List[Dict[str, str]]:
    """
    Enhanced scraping with better waiting and debugging.
    """
    try:
        with get_chrome_driver(debug_mode=debug_mode) as driver:
            logger.info(f"Navigating to {FORESTRY_IMAGES_URL}")
            driver.get(FORESTRY_IMAGES_URL)
            
            # Wait longer for initial load
            logger.info("Waiting for page to load...")
            time.sleep(5)
            
            # Save initial state for debugging
            if debug_mode:
                save_page_screenshot(driver, "initial_page.png")
                save_page_html(driver, "initial_page.html")
            
            # Wait for specific element that indicates content is loaded
            try:
                # Try to wait for any image or content
                WebDriverWait(driver, 15).until(
                    EC.presence_of_element_located((By.XPATH, "//img | //div[contains(@class, 'group')]"))
                )
                logger.info("Content detected on page")
            except TimeoutException:
                logger.warning("Timeout waiting for content, continuing anyway")
            
            # Enhanced scrolling
            scroll_and_wait_for_images(driver)
            
            # Wait more for images to load
            logger.info("Waiting for images to load...")
            time.sleep(3)
            
            # Save final state
            if debug_mode:
                save_page_screenshot(driver, "final_page.png")
                save_page_html(driver, "final_page.html")
            
            # Count visible images
            img_elements = driver.find_elements(By.TAG_NAME, "img")
            logger.info(f"Browser sees {len(img_elements)} img elements")
            
            # Get page source
            page_source = driver.page_source
            logger.info(f"Page source length: {len(page_source)} characters")
            
            # Check if our target HTML is in the source
            if 'bg-white dark:bg-neutral-900 border' in page_source:
                logger.info("Target HTML structure found in page source!")
            else:
                logger.warning("Target HTML structure NOT found in page source")
            
            # Save a sample of the HTML for inspection
            with open("page_sample.html", "w", encoding="utf-8") as f:
                f.write(page_source[:5000])  # First 5000 chars
        
        # Parse the page
        soup = BeautifulSoup(page_source, "html.parser")
        
        # Parse image data
        image_data = parse_image_data_enhanced(soup)
        logger.info(f"Successfully extracted {len(image_data)} images")
        
        # Log what we found
        if image_data:
            logger.info(f"First 5 image URLs found:")
            for i, img in enumerate(image_data[:5], 1):
                logger.info(f"  {i}. {img['image_id']}: {img['url']}")
        
        # Download images if requested
        if should_download and image_data:
            downloaded = download_image_files(image_data)
            logger.info(f"Downloaded {downloaded}/{len(image_data)} images")
        
        return image_data
        
    except Exception as e:
        logger.error(f"Error during scraping: {e}", exc_info=True)
        return []


def analyze_page_structure(soup: BeautifulSoup):
    """
    Analyze the page structure to understand what's available.
    """
    logger.info("\n" + "="*50)
    logger.info("PAGE STRUCTURE ANALYSIS")
    logger.info("="*50)
    
    # Count different elements
    all_divs = soup.find_all('div')
    all_imgs = soup.find_all('img')
    all_scripts = soup.find_all('script')
    
    logger.info(f"Total div elements: {len(all_divs)}")
    logger.info(f"Total img elements: {len(all_imgs)}")
    logger.info(f"Total script elements: {len(all_scripts)}")
    
    # Check for bugwoodcloud images
    bugwood_imgs = soup.find_all('img', src=re.compile(r'bugwoodcloud\.org'))
    logger.info(f"Bugwoodcloud images: {len(bugwood_imgs)}")
    
    # Check for specific classes
    class_counts = {}
    for div in all_divs[:100]:  # Check first 100 divs
        classes = div.get('class', [])
        if classes:
            for cls in classes:
                class_counts[cls] = class_counts.get(cls, 0) + 1
    
    logger.info("\nMost common div classes:")
    for cls, count in sorted(class_counts.items(), key=lambda x: x[1], reverse=True)[:10]:
        logger.info(f"  {cls}: {count}")
    
    # Check for image URLs pattern
    img_urls = []
    for img in all_imgs:
        src = img.get('src', '')
        if src and 'bugwoodcloud.org' in src:
            img_urls.append(src)
    
    logger.info(f"\nUnique bugwoodcloud image URLs: {len(set(img_urls))}")
    
    return {
        'total_divs': len(all_divs),
        'total_imgs': len(all_imgs),
        'bugwood_imgs': len(bugwood_imgs),
        'class_counts': class_counts,
        'img_urls': img_urls
    }


def main():
    """
    Main function with multiple options.
    """
    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('forestry_scraper.log', encoding='utf-8'),
            logging.StreamHandler()
        ]
    )
    
    print("\n" + "="*80)
    print("FORESTRY IMAGES SCRAPER - ENHANCED VERSION")
    print("="*80)
    
    print("\nThis version has multiple strategies to extract images.")
    print("If the normal method doesn't work, try the debug mode.\n")
    
    print("OPTIONS:")
    print("1. Normal mode (extract and optionally download)")
    print("2. Debug mode (visible browser, saves screenshots)")
    print("3. Analyze page structure only")
    print("4. Test with sample HTML (if you have saved HTML)")
    
    choice = input("\nEnter your choice (1-4): ").strip()
    
    if choice == "1":
        debug_mode = False
        should_download = input("Download images? (yes/no): ").lower() in ['yes', 'y']
        max_images = None
        
        if should_download:
            limit = input("Limit to how many images? (press Enter for all): ").strip()
            if limit.isdigit():
                max_images = int(limit)
    
    elif choice == "2":
        debug_mode = True
        should_download = input("Download images? (yes/no): ").lower() in ['yes', 'y']
        max_images = 10  # Limit for debug mode
        print("\nDEBUG MODE: Browser will be visible. Watch what happens!")
        print("Screenshots and HTML will be saved for analysis.")
    
    elif choice == "3":
        # Just analyze structure
        print("\nAnalyzing page structure...")
        with get_chrome_driver(debug_mode=False) as driver:
            driver.get(FORESTRY_IMAGES_URL)
            time.sleep(5)
            soup = BeautifulSoup(driver.page_source, "html.parser")
            analysis = analyze_page_structure(soup)
        
        print(f"\nAnalysis complete. Check the log file for details.")
        return
    
    elif choice == "4":
        # Test with saved HTML
        html_file = input("Enter HTML file path: ").strip()
        if os.path.exists(html_file):
            with open(html_file, 'r', encoding='utf-8') as f:
                html_content = f.read()
            soup = BeautifulSoup(html_content, "html.parser")
            image_data = parse_image_data_enhanced(soup)
            
            print(f"\nFound {len(image_data)} images in HTML file")
            if image_data:
                df = pd.DataFrame(image_data)
                df.to_csv('extracted_from_html.csv', index=False)
                print("Saved to extracted_from_html.csv")
        return
    
    else:
        print("Invalid choice. Using normal mode.")
        debug_mode = False
        should_download = True
        max_images = 20
    
    # Run the scraper
    print(f"\nStarting scraping in {'DEBUG' if debug_mode else 'NORMAL'} mode...")
    print("-" * 40)
    
    data = scrape_forestry_images_enhanced(
        should_download=should_download,
        debug_mode=debug_mode
    )
    
    if data:
        # Limit if specified
        if max_images and len(data) > max_images:
            print(f"\nLimiting to first {max_images} images...")
            data = data[:max_images]
        
        # Save to CSV
        df = pd.DataFrame(data)
        csv_file = "forestry_images_data.csv"
        df.to_csv(csv_file, index=False, encoding='utf-8')
        
        print(f"\n✅ SUCCESS!")
        print(f"Found: {len(data)} images")
        print(f"CSV file: {csv_file}")
        
        if should_download:
            print(f"Downloaded to: forestry_images/")
        
        # Show sample
        print(f"\nFirst 5 images:")
        for i, img in enumerate(data[:5], 1):
            print(f"{i}. ID: {img['image_id']}")
            print(f"   Disease: {img.get('disease', 'N/A')}")
            print(f"   URL: {img['url'][:80]}...")
        
        # Also save to JSON for easier inspection
        json_file = "forestry_images_data.json"
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"\nJSON file: {json_file}")
        
    else:
        print("\n❌ FAILED: No images found")
        print("Check forestry_scraper.log for details")
    
    print("\n" + "="*80)
    print("PROCESS COMPLETED")
    print("="*80)


if __name__ == "__main__":
    main()