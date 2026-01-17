import pandas as pd

data = {
    'Name': ['Bulk Item C', 'Bulk Item D'],
    'Code': ['BLK-C', 'BLK-D'],
    'Cost': [12.00, 25.00],
    'QTY': [10, 5]
}

df = pd.DataFrame(data)
df.to_excel('test_stock_noprice.xlsx', index=False)
print("Created test_stock_noprice.xlsx")
