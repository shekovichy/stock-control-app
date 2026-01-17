import pandas as pd

# Duplicate items to test UPSERT
data = {
    'Name': ['Bulk Item Rep', 'Bulk Item Rep'],
    'Code': ['BLK-REP', 'BLK-REP'],
    'Cost': [5.00, 5.00],
    'QTY': [10, 10]
}

df = pd.DataFrame(data)
df.to_excel('test_stock_duplicates.xlsx', index=False)
print("Created test_stock_duplicates.xlsx")
