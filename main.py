import google.generativeai as genai
import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
import pyodbc
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware

# Load biến môi trường
load_dotenv()

# Kiểm tra biến môi trường
required_env_vars = ["GEMINI_API_KEY", "DB_SERVER", "DB_NAME", "DB_USER", "DB_PASSWORD"]
for var in required_env_vars:
    if not os.getenv(var):
        raise ValueError(f"Missing environment variable: {var}")

# Cấu hình Gemini
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

# Chuỗi kết nối đến SQL Server
conn_str = (
    r"DRIVER={ODBC Driver 17 for SQL Server};"
    f"SERVER={os.getenv('DB_SERVER')};"
    f"DATABASE={os.getenv('DB_NAME')};"
    f"UID={os.getenv('DB_USER')};"
    f"PWD={os.getenv('DB_PASSWORD')};"
)

# Khởi tạo FastAPI
app = FastAPI(
    title="Products Chatbot API",
    description="API chatbot sử dụng Gemini và SQL Server để truy vấn bảng Products.",
    version="1.0.0"
)

# Cấu hình CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Schema request
class ChatRequest(BaseModel):
    prompt: str

# Hàm query DB
def query_database(query):
    try:
        print(f"Attempting to connect with: {conn_str}")
        conn = pyodbc.connect(conn_str, timeout=5)  # Thêm timeout để tránh treo
        cursor = conn.cursor()
        cursor.execute(query)
        results = cursor.fetchall()
        columns = [column[0] for column in cursor.description]
        cursor.close()
        conn.close()
        return [dict(zip(columns, row)) for row in results]
    except pyodbc.Error as e:
        print(f"Database error: {str(e)}")
        return None
    except Exception as e:
        print(f"Unexpected error: {str(e)}")
        return None

# Endpoint chat
@app.post("/chat")
async def chat(request: ChatRequest):
    user_input = request.prompt.lower()

    # Nếu câu hỏi có chứa từ khóa liên quan tới sản phẩm -> query DB
    if "sản phẩm" in user_input or "product" in user_input:
        query = """
        SELECT TOP 5 Id, NameVi, Price, OldPrice, Discount, Image 
        FROM dbo.Products 
        WHERE IsDeleted = 0 
        ORDER BY CreatedDate DESC
        """
        results = query_database(query)
        if results:
            return {
                "products": results,
                "promptResponse": f"Tìm thấy {len(results)} sản phẩm trong cơ sở dữ liệu."
            }
        raise HTTPException(status_code=500, detail="Không tìm thấy sản phẩm hoặc lỗi kết nối cơ sở dữ liệu.")

    # Nếu không thì gọi Gemini
    try:
        model = genai.GenerativeModel("gemini-2.0-flash")
        project_context = "Bạn là chatbot của Sani, chuyên hỗ trợ người dùng về sản phẩm trong Sani."
        prompt = f"{project_context}\nCâu hỏi: {request.prompt}"
        response = model.generate_content(prompt)
        return {"promptResponse": response.text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi khi gọi Gemini API: {str(e)}")

# Run app
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)