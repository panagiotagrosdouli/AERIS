"""Browser acceptance check for the generated report, not a fixture."""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

path=Path(sys.argv[1]).resolve()
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={"width":1440,"height":1200})
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto(path.as_uri())
    page.locator("#kpis .metric").first.wait_for()
    assert page.locator("#kpis .metric").count()==5
    assert page.locator("#metrics tr").count()==3
    assert int(page.locator("#ts").get_attribute("max"))>0
    before=page.locator("#tt").inner_text()
    page.locator("#tr").select_option("20")
    page.locator("#tp").click()
    page.wait_for_function("(before) => document.getElementById('tt').textContent !== before",arg=before,timeout=5000)
    page.locator("#tp").click()
    if page.locator("#flightwrap").is_visible():
        assert int(page.locator("#fs").get_attribute("max"))>0
        page.locator("#yaw").fill("60")
        page.locator("#pitch").fill("50")
    data=page.locator("#data").text_content()
    import json
    extra=json.loads(data).get("additional",{})
    for key,title in (("colmap","COLMAP sparse reconstruction"),("px4","PX4 / Gazebo telemetry")):
        if key in extra:assert page.get_by_role("heading",name=title,exact=True).is_visible()
    if json.loads(data).get("aligned_flight"):
        assert page.locator("#overlay-controls").is_visible()
        assert int(page.locator("#overlay-time").get_attribute("max"))>0
        old=page.locator("#overlay-label").inner_text()
        page.locator("#overlay-time").fill(page.locator("#overlay-time").get_attribute("max"))
        assert page.locator("#overlay-label").inner_text()!=old
        page.locator("#show-uav").uncheck()
    if json.loads(data).get("synchronized"):
        assert page.locator("#sync-controls").is_visible()
        page.locator("#next-epoch").click()
        assert "2 planner UAVs" in page.locator("#sync-label").inner_text()
        page.locator("#sync-policy").select_option("nearest")
        assert "2 planner UAVs" in page.locator("#sync-label").inner_text()
    for key,title in (("validation","Multi-scenario active perception"),("vision","CrackForest segmentation"),("pavement","Observed pavement condition — Ontario"),("decision","Predictive decision value"),("capacity","Capacity-aware decision value")):
        if key in extra:assert page.get_by_role("heading",name=title,exact=True).is_visible()
    for key,title in (("temporal","Historical pavement prediction"),("pavement_voi","Observed pavement decision value"),("pavement_voi","Pavement paired sensitivity")):
        if key in extra:assert page.get_by_role("heading",name=title,exact=True).is_visible()
    for key,title in (("resources","Resource-constrained UAV cooperation"),("adaptive","Adaptive redundancy-aware cooperation")):
        if key in extra:
            assert page.get_by_role("heading",name=title,exact=True).is_visible()
            assert page.get_by_role("heading",name=title+" — paired sensitivity",exact=True).is_visible()
    if "pareto" in extra:
        assert page.get_by_role("heading",name="Empirical Pareto policy selection",exact=True).is_visible()
        assert page.get_by_role("heading",name="Held-out scenario policy selection",exact=True).is_visible()
    assert not errors,errors
    page.screenshot(path=str(path.with_suffix(".png")),full_page=True)
    browser.close()
