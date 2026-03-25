from http.server import BaseHTTPRequestHandler
import json
import sys
import os

# Append root to path to import enterprise_report
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from enterprise_report import EnterpriseReportGenerator

class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        content_length = int(self.headers['Content-Length'])
        body = json.loads(self.rfile.read(content_length))
        
        # Instantiate the new Enterprise Report Generator
        generator = EnterpriseReportGenerator(body.get('audit_results', {}))
        pdf_bytes = generator.generate()
        
        self.send_response(200)
        self.send_header('Content-type', 'application/pdf')
        self.send_header('Content-Disposition', 'attachment; filename="Enterprise_Audit_Report.pdf"')
        self.end_headers()
        self.wfile.write(pdf_bytes)
