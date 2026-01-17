import pandas as pd

data = {
    'Code': [1001, 1002, 'ABC-123', 5555],
    'Name': ['Test Item Alpha', 'Test Item Beta', 'Test Item Gamma', 'Item 5555'],
    'Price': [10.50, 20.00, 100.00, 5.55],
    'Category': ['Test', 'Test', 'Special', 'General'],
    'Discount': [0, 10, 50, 0]
}

df = pd.DataFrame(data)
df.to_excel('test_upload_debug.xlsx', index=False)
print("Created test_upload_debug.xlsx")
