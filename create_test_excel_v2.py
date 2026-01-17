import pandas as pd

data = {
    'Branch': ['Main Warehouse', 'Main Warehouse', 'Branch 1'],
    'Name': ['Bulk Item A', 'Bulk Item B', 'Bulk Item A'],
    'Code': ['BLK-A', 'BLK-B', 'BLK-A'],
    'Cost': [8.00, 15.00, 8.00],
    'Price': [10.50, 20.00, 10.50],
    'QTY': [100, 50, 25]
}

df = pd.DataFrame(data)
df.to_excel('test_stock_cost.xlsx', index=False)
print("Created test_stock_cost.xlsx")
