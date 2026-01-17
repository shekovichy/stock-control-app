import pandas as pd

data = {
    'Name': ['Bulk Item A', 'Bulk Item B'],
    'Code': ['BLK-A', 'BLK-B'],
    'Cost': [8.00, 15.00],
    'Price': [10.50, 20.00],
    'QTY': [55, 30]
}

df = pd.DataFrame(data)
df.to_excel('test_stock_nobranch.xlsx', index=False)
print("Created test_stock_nobranch.xlsx")
