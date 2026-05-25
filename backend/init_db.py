# init_db.py
from app.config import Base, engine

# 🔥 强制导入 User 模型，让SQLAlchemy识别到
from app.models import User

# 创建所有表
Base.metadata.create_all(bind=engine)
print("✅ 数据库表创建成功！users 表已生成")
