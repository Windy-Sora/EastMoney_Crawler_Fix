import pandas as pd
import os


class ExcelHandler(object):

    def __init__(self, file_name: str, folder: str = ""):
        self.file_name = file_name if file_name.endswith(".xlsx") else f"{file_name}.xlsx"
        base_dir = os.path.dirname(os.path.abspath(__file__))
        if folder:
            base_dir = os.path.join(base_dir, folder)
            os.makedirs(base_dir, exist_ok=True)
        self.file_path = os.path.join(base_dir, self.file_name)

    def insert_many(self, li_dict):
        if not li_dict:
            return
        
        df = pd.DataFrame(li_dict)
        
        if os.path.exists(self.file_path):
            try:
                existing_df = pd.read_excel(self.file_path)
            except:
                existing_df = pd.DataFrame()
            df = pd.concat([existing_df, df], ignore_index=True)
        
        try:
            df.to_excel(self.file_path, index=False)
            # print(f"写入成功，文件地址: {self.file_path}")
        except Exception as e:
            print(f"写入失败: {e}")

    def find(self, query=None, projection=None):
        if not os.path.exists(self.file_path):
            return []
        
        df = pd.read_excel(self.file_path)
        
        if query:
            for key, value in query.items():
                if isinstance(value, dict):
                    for op, val in value.items():
                        if op == '$gte':
                            df = df[df[key] >= val]
                        elif op == '$lte':
                            df = df[df[key] <= val]
                        elif op == '$ne':
                            df = df[df[key] != val]
                else:
                    df = df[df[key] == value]
        
        if projection:
            columns = [k for k, v in projection.items() if v == 1 and k != '_id']
            if '_id' in projection and projection['_id'] == 1:
                columns.insert(0, '_id')
            df = df[columns]
        
        return df.to_dict('records')

    def find_one(self, query=None, projection=None):
        results = self.find(query, projection)
        return results[0] if results else None

    def find_first(self):
        if not os.path.exists(self.file_path):
            return None
        
        df = pd.read_excel(self.file_path)
        if df.empty:
            return None
        
        return df.iloc[0].to_dict()

    def find_last(self):
        if not os.path.exists(self.file_path):
            return None
        
        df = pd.read_excel(self.file_path)
        if df.empty:
            return None
        
        return df.iloc[-1].to_dict()

    def count_documents(self):
        if not os.path.exists(self.file_path):
            return 0
        
        df = pd.read_excel(self.file_path)
        return len(df)