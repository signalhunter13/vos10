import requests
import sys
import json
import time
from datetime import datetime
from typing import Dict, Any, Optional

class EquityValuationAPITester:
    def __init__(self, base_url="https://dcf-modeling-1.preview.emergentagent.com"):
        self.base_url = base_url
        self.tests_run = 0
        self.tests_passed = 0
        self.project_id = None
        self.document_id = None
        
    def run_test(self, name: str, method: str, endpoint: str, expected_status: int, 
                 data: Optional[Dict] = None, files: Optional[Dict] = None) -> tuple[bool, Dict]:
        """Run a single API test"""
        url = f"{self.base_url}/api/{endpoint}"
        headers = {'Content-Type': 'application/json'} if not files else {}
        
        self.tests_run += 1
        print(f"\n🔍 Testing {name}...")
        print(f"   URL: {url}")
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=headers)
            elif method == 'POST':
                if files:
                    response = requests.post(url, data=data, files=files)
                else:
                    response = requests.post(url, json=data, headers=headers)
            elif method == 'PUT':
                response = requests.put(url, json=data, headers=headers)
            elif method == 'DELETE':
                response = requests.delete(url, headers=headers)
            else:
                raise ValueError(f"Unsupported method: {method}")

            success = response.status_code == expected_status
            if success:
                self.tests_passed += 1
                print(f"✅ Passed - Status: {response.status_code}")
                try:
                    return success, response.json()
                except:
                    return success, {}
            else:
                print(f"❌ Failed - Expected {expected_status}, got {response.status_code}")
                print(f"   Response: {response.text[:500]}")
                try:
                    return False, response.json()
                except:
                    return False, {"error": response.text}

        except Exception as e:
            print(f"❌ Failed - Error: {str(e)}")
            return False, {"error": str(e)}

    def test_root_endpoint(self):
        """Test root API endpoint"""
        return self.run_test("Root API", "GET", "", 200)

    def test_create_project(self):
        """Test project creation"""
        project_data = {
            "name": f"Test Project {datetime.now().strftime('%H%M%S')}",
            "industry": "industrials"
        }
        success, response = self.run_test("Create Project", "POST", "projects", 200, project_data)
        if success and 'id' in response:
            self.project_id = response['id']
            print(f"   Created project ID: {self.project_id}")
        return success, response

    def test_list_projects(self):
        """Test listing projects"""
        return self.run_test("List Projects", "GET", "projects", 200)

    def test_get_project(self):
        """Test getting specific project"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        return self.run_test("Get Project", "GET", f"projects/{self.project_id}", 200)

    def test_update_project_industry(self):
        """Test updating project industry (should trigger re-conditioning)"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        
        update_data = {"industry": "energy"}
        return self.run_test("Update Project Industry", "PUT", f"projects/{self.project_id}", 200, update_data)

    def test_upload_document(self):
        """Test document upload"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        
        # Create a simple test file
        test_content = b"Test document content for equity valuation"
        files = {'file': ('test_document.txt', test_content, 'text/plain')}
        data = {'doc_class': 'annual_report'}
        
        success, response = self.run_test("Upload Document", "POST", f"projects/{self.project_id}/documents", 200, data, files)
        if success and 'id' in response:
            self.document_id = response['id']
            print(f"   Uploaded document ID: {self.document_id}")
        return success, response

    def test_list_documents(self):
        """Test listing documents"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        return self.run_test("List Documents", "GET", f"projects/{self.project_id}/documents", 200)

    def test_delete_document(self):
        """Test document deletion"""
        if not self.document_id:
            print("❌ No document ID available for testing")
            return False, {}
        return self.run_test("Delete Document", "DELETE", f"documents/{self.document_id}", 200)

    def test_get_historicals(self):
        """Test getting historicals (should create default if not exists)"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        return self.run_test("Get Historicals", "GET", f"projects/{self.project_id}/historicals", 200)

    def test_update_historicals(self):
        """Test updating historicals with sample data"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        
        # Get current historicals first
        success, historicals = self.test_get_historicals()
        if not success:
            return False, {}
        
        # Update with sample revenue data
        historicals['income_statement']['revenue'] = [100, 110, 120, 130, 140]
        historicals['income_statement']['ebit'] = [10, 12, 14, 16, 18]
        historicals['balance_sheet']['shares'] = [10, 10, 10, 10, 10]
        
        return self.run_test("Update Historicals", "PUT", f"projects/{self.project_id}/historicals", 200, historicals)

    def test_get_dcf_assumptions(self):
        """Test getting DCF assumptions"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        return self.run_test("Get DCF Assumptions", "GET", f"projects/{self.project_id}/modes/dcf/assumptions?scenario=base", 200)

    def test_update_dcf_assumptions(self):
        """Test updating DCF assumptions"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        
        # Get current assumptions
        success, assumptions = self.test_get_dcf_assumptions()
        if not success:
            return False, {}
        
        # Lock some required assumptions
        groups = assumptions.get('groups', {})
        for group_name, cards in groups.items():
            for card in cards:
                if card['key'] in ['ebit_margin', 'tax_rate', 'rf', 'erp', 'beta']:
                    card['locked'] = True
        
        update_data = {"groups": groups}
        return self.run_test("Update DCF Assumptions", "PUT", f"projects/{self.project_id}/modes/dcf/assumptions?scenario=base", 200, update_data)

    def test_dcf_run_should_fail(self):
        """Test DCF run should fail without all required assumptions locked"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        
        success, response = self.run_test("DCF Run (Should Fail)", "POST", f"projects/{self.project_id}/modes/dcf/run?scenario=base", 200)
        
        # Check if it actually failed
        if success and response.get('status') == 'failed':
            print("✅ DCF correctly failed due to missing locked assumptions")
            return True, response
        else:
            print("❌ DCF should have failed but didn't")
            return False, response

    def test_lock_all_dcf_assumptions(self):
        """Test locking all DCF assumptions"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        
        # Get current assumptions
        success, assumptions = self.test_get_dcf_assumptions()
        if not success:
            return False, {}
        
        # Lock ALL assumptions
        groups = assumptions.get('groups', {})
        for group_name, cards in groups.items():
            for card in cards:
                card['locked'] = True
        
        update_data = {"groups": groups}
        return self.run_test("Lock All DCF Assumptions", "PUT", f"projects/{self.project_id}/modes/dcf/assumptions?scenario=base", 200, update_data)

    def test_dcf_run_should_succeed(self):
        """Test DCF run should succeed with all assumptions locked"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        
        success, response = self.run_test("DCF Run (Should Succeed)", "POST", f"projects/{self.project_id}/modes/dcf/run?scenario=base", 200)
        
        # Check if it succeeded
        if success and response.get('status') == 'success':
            print("✅ DCF correctly succeeded with locked assumptions")
            return True, response
        else:
            print("❌ DCF should have succeeded but didn't")
            print(f"   Status: {response.get('status')}")
            print(f"   Validation: {response.get('validation')}")
            return False, response

    def test_get_latest_dcf_run(self):
        """Test getting latest DCF run"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        return self.run_test("Get Latest DCF Run", "GET", f"projects/{self.project_id}/modes/dcf/latest-run?scenario=base", 200)

    def test_ai_suggestions(self):
        """Test AI suggestions for assumptions"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        
        print("   Note: AI suggestions may take a few seconds...")
        success, response = self.run_test("AI Suggestions", "POST", f"projects/{self.project_id}/modes/dcf/assumptions/suggest?scenario=base", 200)
        
        if success:
            if response.get('status') == 'ok':
                print("✅ AI suggestions returned successfully")
            elif response.get('status') == 'error':
                print(f"⚠️  AI suggestions failed: {response.get('error')}")
        
        return success, response

    def test_comps_peers(self):
        """Test comps peers functionality"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        
        # Get peers
        success, peers = self.run_test("Get Comps Peers", "GET", f"projects/{self.project_id}/comps/peers", 200)
        if not success:
            return False, {}
        
        # Add sample peer data
        peers['peers'] = [
            {
                "key": "peer1",
                "name": "Test Peer 1",
                "ev": 1000,
                "ebitda": 100,
                "net_income": 50,
                "shares": 10
            },
            {
                "key": "peer2", 
                "name": "Test Peer 2",
                "ev": 2000,
                "ebitda": 180,
                "net_income": 90,
                "shares": 20
            }
        ]
        
        return self.run_test("Update Comps Peers", "PUT", f"projects/{self.project_id}/comps/peers", 200, peers)

    def test_comps_run(self):
        """Test comps run"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        
        # First lock comps assumptions
        success, assumptions = self.run_test("Get Comps Assumptions", "GET", f"projects/{self.project_id}/modes/comps/assumptions?scenario=base", 200)
        if success:
            groups = assumptions.get('groups', {})
            for group_name, cards in groups.items():
                for card in cards:
                    card['locked'] = True
            
            update_data = {"groups": groups}
            self.run_test("Lock Comps Assumptions", "PUT", f"projects/{self.project_id}/modes/comps/assumptions?scenario=base", 200, update_data)
        
        return self.run_test("Comps Run", "POST", f"projects/{self.project_id}/modes/comps/run?scenario=base", 200)

    def test_multiples_run(self):
        """Test multiples run"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        
        # First lock multiples assumptions (current price)
        success, assumptions = self.run_test("Get Multiples Assumptions", "GET", f"projects/{self.project_id}/modes/multiples/assumptions?scenario=base", 200)
        if success:
            groups = assumptions.get('groups', {})
            for group_name, cards in groups.items():
                for card in cards:
                    if card['key'] == 'current_price':
                        card['value'] = 50.0
                        card['locked'] = True
            
            update_data = {"groups": groups}
            self.run_test("Lock Multiples Assumptions", "PUT", f"projects/{self.project_id}/modes/multiples/assumptions?scenario=base", 200, update_data)
        
        return self.run_test("Multiples Run", "POST", f"projects/{self.project_id}/modes/multiples/run?scenario=base", 200)

    def test_valuation_summary(self):
        """Test valuation summary"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        
        # Get summary
        success, summary = self.run_test("Get Valuation Summary", "GET", f"projects/{self.project_id}/valuation-summary", 200)
        if not success:
            return False, {}
        
        # Update narrative
        narrative_data = {"narrative": "Test investment thesis and analysis summary."}
        return self.run_test("Update Valuation Summary", "PUT", f"projects/{self.project_id}/valuation-summary", 200, narrative_data)

    def test_excel_exports(self):
        """Test Excel export endpoints"""
        if not self.project_id:
            print("❌ No project ID available for testing")
            return False, {}
        
        results = []
        
        # Test DCF export
        success, _ = self.run_test("DCF Excel Export", "GET", f"projects/{self.project_id}/modes/dcf/export.xlsx?scenario=base", 200)
        results.append(("DCF Export", success))
        
        # Test Comps export  
        success, _ = self.run_test("Comps Excel Export", "GET", f"projects/{self.project_id}/modes/comps/export.xlsx?scenario=base", 200)
        results.append(("Comps Export", success))
        
        # Test Multiples export
        success, _ = self.run_test("Multiples Excel Export", "GET", f"projects/{self.project_id}/modes/multiples/export.xlsx?scenario=base", 200)
        results.append(("Multiples Export", success))
        
        return all(result[1] for result in results), results

def main():
    print("🚀 Starting Equity Valuation API Testing...")
    print("=" * 60)
    
    tester = EquityValuationAPITester()
    
    # Test sequence
    test_sequence = [
        ("Root Endpoint", tester.test_root_endpoint),
        ("Create Project", tester.test_create_project),
        ("List Projects", tester.test_list_projects),
        ("Get Project", tester.test_get_project),
        ("Update Project Industry", tester.test_update_project_industry),
        ("Upload Document", tester.test_upload_document),
        ("List Documents", tester.test_list_documents),
        ("Delete Document", tester.test_delete_document),
        ("Get Historicals", tester.test_get_historicals),
        ("Update Historicals", tester.test_update_historicals),
        ("Get DCF Assumptions", tester.test_get_dcf_assumptions),
        ("DCF Run Should Fail", tester.test_dcf_run_should_fail),
        ("Lock All DCF Assumptions", tester.test_lock_all_dcf_assumptions),
        ("DCF Run Should Succeed", tester.test_dcf_run_should_succeed),
        ("Get Latest DCF Run", tester.test_get_latest_dcf_run),
        ("AI Suggestions", tester.test_ai_suggestions),
        ("Comps Peers", tester.test_comps_peers),
        ("Comps Run", tester.test_comps_run),
        ("Multiples Run", tester.test_multiples_run),
        ("Valuation Summary", tester.test_valuation_summary),
        ("Excel Exports", tester.test_excel_exports),
    ]
    
    failed_tests = []
    
    for test_name, test_func in test_sequence:
        try:
            success, response = test_func()
            if not success:
                failed_tests.append(test_name)
        except Exception as e:
            print(f"❌ {test_name} - Exception: {str(e)}")
            failed_tests.append(test_name)
        
        # Small delay between tests
        time.sleep(0.5)
    
    # Print results
    print("\n" + "=" * 60)
    print(f"📊 Test Results: {tester.tests_passed}/{tester.tests_run} passed")
    
    if failed_tests:
        print(f"\n❌ Failed Tests ({len(failed_tests)}):")
        for test in failed_tests:
            print(f"   - {test}")
    else:
        print("\n✅ All tests passed!")
    
    print(f"\n🆔 Project ID for frontend testing: {tester.project_id}")
    
    return 0 if len(failed_tests) == 0 else 1

if __name__ == "__main__":
    sys.exit(main())