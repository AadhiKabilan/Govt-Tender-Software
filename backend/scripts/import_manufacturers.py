#!/usr/bin/env python
"""
Script to parse database_details.pdf and import manufacturer/product data into the database.
"""
import re
import sys
import pdfplumber
from sqlalchemy.orm import Session

# Add backend src to path
sys.path.insert(0, r"C:\Aadhi Kabilan\Projects\Govt Tender Software\backend")

from src.core.database import SessionLocal
from src.common.models import Manufacturer, Product


def clean_text(text):
    """Clean extracted text from PDF."""
    if text is None:
        return ""
    # Remove special characters and normalize whitespace
    text = text.replace('，', ',').replace('．', '.')
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def parse_company_block(text):
    """Parse a single company block from PDF text."""
    data = {}

    patterns = {
        'name': r'Company:\s*([^\n]+)',
        'address': r'Address:\s*([^\n]+(?:\n[^\n]+)*)',
        'contact_person': r'Contact Person:\s*([^\n]+)',
        'phone': r'Phone:\s*([^\n]+)',
        'mobile': r'Mobile No:\s*([^\n]+)',
        'email': r'Email:\s*([^\n]+)',
        'web': r'Web:\s*([^\n]+)',
        'products': r'Product\(s\):\s*([^\n]+(?:\n[^\n]+)*)',
    }

    for key, pattern in patterns.items():
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            data[key] = clean_text(match.group(1))

    return data


def parse_pdf(pdf_path):
    """Parse the PDF and extract company data."""
    companies = []

    with pdfplumber.open(pdf_path) as pdf:
        full_text = ""
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                full_text += text + "\n\n"

    # Split by company entries (each starts with a company name)
    # The pattern seems to be: number at end of page + company name
    company_blocks = re.split(r'\n\d+\n(?=[A-Z])', full_text)

    for block in company_blocks:
        block = block.strip()
        if not block or len(block) < 20:
            continue

        # Try to extract company name from first line
        lines = block.split('\n')
        first_line = lines[0].strip()

        # Skip if it's just a page number or empty
        if first_line.isdigit() or len(first_line) < 2:
            continue

        parsed = parse_company_block(block)
        if parsed.get('name'):
            companies.append(parsed)

    return companies


def import_to_database(companies):
    """Import parsed companies into database."""
    db = SessionLocal()
    created = 0
    updated = 0
    skipped = 0

    try:
        for company in companies:
            name = company.get('name', '').strip()
            if not name:
                skipped += 1
                continue

            # Check if manufacturer exists
            manufacturer = db.query(Manufacturer).filter(
                Manufacturer.name.ilike(name)
            ).first()

            manufacturer_data = {
                'name': name,
                'address': company.get('address', ''),
                'contact_person': company.get('contact_person', ''),
                'phone': company.get('phone', ''),
                'mobile': company.get('mobile', ''),
                'email': company.get('email', ''),
                'website': company.get('web', ''),
            }

            if manufacturer:
                # Update existing
                for key, value in manufacturer_data.items():
                    if value and key != 'name':
                        setattr(manufacturer, key, value)
                updated += 1
            else:
                # Create new
                manufacturer = Manufacturer(**manufacturer_data)
                db.add(manufacturer)
                db.flush()
                created += 1

            # Parse and add products
            products_text = company.get('products', '')
            if products_text:
                # Split products by common delimiters
                product_names = re.split(r'[,;]|\band\b', products_text)
                for prod_name in product_names:
                    prod_name = prod_name.strip()
                    if prod_name and len(prod_name) > 2:
                        # Check if product already exists for this manufacturer
                        existing_product = db.query(Product).filter(
                            Product.manufacturer_id == manufacturer.id,
                            Product.name.ilike(prod_name)
                        ).first()

                        if not existing_product:
                            product = Product(
                                manufacturer_id=manufacturer.id,
                                name=prod_name[:256],
                                description=products_text[:1000],
                                category='',
                                sku_code='',
                                unit='',
                                hsn_code='',
                                brand='',
                            )
                            db.add(product)

        db.commit()
        print(f"Import completed: {created} created, {updated} updated, {skipped} skipped")

    except Exception as e:
        db.rollback()
        print(f"Error during import: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    pdf_path = r"C:\Aadhi Kabilan\Projects\Govt Tender Software\database_details.pdf"

    print("Parsing PDF...")
    companies = parse_pdf(pdf_path)
    print(f"Found {len(companies)} companies")

    # Show first few for verification
    for i, c in enumerate(companies[:3]):
        print(f"\nCompany {i+1}: {c.get('name')}")
        print(f"  Address: {c.get('address', '')[:80]}")
        print(f"  Contact: {c.get('contact_person')}")
        print(f"  Phone: {c.get('phone')}")
        print(f"  Email: {c.get('email')}")
        print(f"  Website: {c.get('web')}")
        print(f"  Products: {c.get('products', '')[:100]}")

    # Confirm before importing
    import sys
    response = input("\nImport into database? (y/n): ")
    if response.lower() == 'y':
        print("Importing...")
        import_to_database(companies)
    else:
        print("Import cancelled.")