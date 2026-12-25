"""End-to-end Selenium functional tests for the voting microservices app."""
import os
import time

from selenium.webdriver.common.by import By

VOTE_URL = os.getenv("APP_URL", "http://127.0.0.1:30080")
RESULT_URL = os.getenv("RESULT_URL", "http://127.0.0.1:30081")


def total_votes(driver):
    driver.get(RESULT_URL)
    text = driver.find_element(By.ID, "total-votes").text
    return int(text.split(":")[-1].strip())


def cast_vote(driver, code):
    driver.get(VOTE_URL)
    driver.find_element(By.CSS_SELECTOR, f'input[name="vote"][value="{code}"]').click()
    driver.find_element(By.ID, "submit-vote").click()
    assert driver.find_element(By.CLASS_NAME, "msg").is_displayed()


def test_vote_page_loads_with_all_options(driver):
    driver.get(VOTE_URL)
    assert "Voting App" in driver.title
    assert driver.find_element(By.CSS_SELECTOR, 'input[value="A"]')
    assert driver.find_element(By.CSS_SELECTOR, 'input[value="B"]')
    assert driver.find_element(By.CSS_SELECTOR, 'input[value="C"]')
    assert driver.find_element(By.ID, "submit-vote").is_enabled()


def test_cast_vote_cats_shows_confirmation(driver):
    cast_vote(driver, "A")
    assert "Vote for Cats recorded" in driver.find_element(By.CLASS_NAME, "msg").text


def test_cast_vote_dogs_and_birds(driver):
    cast_vote(driver, "B")
    assert "Vote for Dogs recorded" in driver.find_element(By.CLASS_NAME, "msg").text
    cast_vote(driver, "C")
    assert "Vote for Birds recorded" in driver.find_element(By.CLASS_NAME, "msg").text


def test_invalid_vote_is_rejected(driver):
    driver.get(VOTE_URL)
    driver.find_element(By.ID, "submit-vote").click()
    assert "Invalid choice" in driver.find_element(By.CLASS_NAME, "error").text


def test_results_page_updates_after_vote(driver):
    before = total_votes(driver)
    cast_vote(driver, "A")
    deadline = time.time() + 40
    while time.time() < deadline:
        if total_votes(driver) >= before + 1:
            break
        time.sleep(1)
    assert total_votes(driver) >= before + 1, "worker did not persist vote into PostgreSQL"
    assert driver.find_element(By.CSS_SELECTOR, 'div[data-vote="A"] .bar').is_displayed()


def test_navigation_from_vote_to_results(driver):
    driver.get(VOTE_URL)
    driver.find_element(By.LINK_TEXT, "Results").click()
    assert "Total votes:" in driver.find_element(By.ID, "total-votes").text
