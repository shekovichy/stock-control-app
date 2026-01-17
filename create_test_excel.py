import pandas as pd

data = {
    'Branch': ['Main Warehouse', 'Main Warehouse', 'Branch 1'],
    'Product Name': ['Bulk Item A', 'Bulk Item B', 'Bulk Item A'],
    'SKU': ['BLK-A', 'BLK-B', 'BLK-A'],
    'Price': [10.50, 20.00, 10.50],
    'Quantity': [100, 50, 25]
}

df = pd.DataFrame(data)
df.to_excel('test_stock.xlsx', index=False)
print("Created test_stock.xlsx")
