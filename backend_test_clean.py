import requests
import sys
import json
import time
from datetime import datetime

def test_backend_with_clean_project():
    base_url = "https://dcf-modeling-1.preview.emergentagent.com"
    project_id = "fcff7d71-aa68-449b-8fb5-fe6192eb09b3"
    
    print("🧪 Testing Backend with Clean Project")
    print(f"Project ID: {project_id}")
    print("=" * 50)
    
    tests_passed = 0
    tests_total = 0
    
    def test_endpoint(name, method, endpoint, expected_status=200, data=None):
        nonlocal tests_passed, tests_total
        tests_total += 1
        
        url = f"{base_url}/api/{endpoint}"
        headers = {'Content-Type': 'application/json'}
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=headers)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=headers)
            elif method == 'PUT':
                response = requests.put(url, json=data, headers=headers)
            
            if response.status_code == expected_status:
                print(f"✅ {name}")
                tests_passed += 1
                return True, response.json() if response.content else {}
            else:
                print(f"❌ {name} - Expected {expected_status}, got {response.status_code}")
                return False, {}
        except Exception as e:
            print(f"❌ {name} - Error: {str(e)}")
            return False, {}
    
    # Test DCF assumptions
    success, assumptions = test_endpoint("Get DCF Assumptions", "GET", f"projects/{project_id}/modes/dcf/assumptions?scenario=base")
    
    if success:
        # Test DCF run should fail (no locked assumptions)
        success, run_result = test_endpoint("DCF Run Should Fail", "POST", f"projects/{project_id}/modes/dcf/run?scenario=base")
        if success and run_result.get('status') == 'failed':
            print("✅ DCF correctly failed due to missing locked assumptions")
        else:
            print("❌ DCF should have failed but didn't")
        
        # Lock some assumptions and add historicals
        groups = assumptions.get('groups', {})
        for group_name, cards in groups.items():
            for card in cards:
                if card['key'] in ['ebit_margin', 'tax_rate', 'rf', 'erp', 'beta', 'cost_of_debt', 'debt_weight', 'terminal_method', 'terminal_growth', 'capacity_base', 'utilization', 'price_base', 'capacity_growth', 'price_growth', 'capex_pct_revenue', 'da_pct_revenue', 'nwc_pct_revenue']:
                    card['locked'] = True
        
        update_data = {"groups": groups}
        test_endpoint("Update DCF Assumptions", "PUT", f"projects/{project_id}/modes/dcf/assumptions?scenario=base", data=update_data)
        
        # Add historicals with revenue
        historicals_data = {
            "project_id": project_id,
            "currency": "USD",
            "years": [2020, 2021, 2022, 2023, 2024],
            "income_statement": {
                "revenue": [100, 110, 120, 130, 140],
                "ebit": [10, 12, 14, 16, 18],
                "da": [5, 5, 6, 6, 7]
            },
            "balance_sheet": {
                "debt": [50, 55, 60, 65, 70],
                "cash": [10, 12, 15, 18, 20],
                "shares": [10, 10, 10, 10, 10],
                "nwc": [8, 9, 10, 11, 12]
            }
        }
        test_endpoint("Update Historicals", "PUT", f"projects/{project_id}/historicals", data=historicals_data)
        
        # Now DCF should succeed
        success, run_result = test_endpoint("DCF Run Should Succeed", "POST", f"projects/{project_id}/modes/dcf/run?scenario=base")
        if success and run_result.get('status') == 'success':
            print("✅ DCF correctly succeeded with locked assumptions")
        else:
            print("❌ DCF should have succeeded but didn't")
            print(f"   Status: {run_result.get('status')}")
    
    # Test Comps
    test_endpoint("Get Comps Assumptions", "GET", f"projects/{project_id}/modes/comps/assumptions?scenario=base")
    
    # Test Multiples
    test_endpoint("Get Multiples Assumptions", "GET", f"projects/{project_id}/modes/multiples/assumptions?scenario=base")
    
    # Test Excel exports
    test_endpoint("DCF Excel Export", "GET", f"projects/{project_id}/modes/dcf/export.xlsx?scenario=base")
    test_endpoint("Comps Excel Export", "GET", f"projects/{project_id}/modes/comps/export.xlsx?scenario=base")
    test_endpoint("Multiples Excel Export", "GET", f"projects/{project_id}/modes/multiples/export.xlsx?scenario=base")
    
    print("\n" + "=" * 50)
    print(f"📊 Backend Test Results: {tests_passed}/{tests_total} passed")
    
    return tests_passed == tests_total

if __name__ == "__main__":
    success = test_backend_with_clean_project()
    sys.exit(0 if success else 1)