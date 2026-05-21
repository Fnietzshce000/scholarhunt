import os
from reportlab.pdfgen import canvas

test_dir = os.path.join(os.getcwd(), 'test_pdfs')
os.makedirs(test_dir, exist_ok=True)

# We will use a real DOI from CrossRef so it fetches real metadata
# For example: 10.1038/nature08527 (a well known Nature paper)
pdf_path = os.path.join(test_dir, 'ugly_name_123_final_v2.pdf')

c = canvas.Canvas(pdf_path)
c.drawString(100, 750, "This is a test PDF document for ScholarHunt Library Manager")
c.drawString(100, 700, "Here is the DOI: 10.1038/nature08527")
c.save()

print(f"Created test PDF at: {pdf_path}")
