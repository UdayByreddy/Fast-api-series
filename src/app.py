from fastapi import FastAPI, HTTPException,File,UploadFile,Form,Depends
from src.schemas import PostCreate,UserRead,UserCreate,UserUpdate
from src.db import create_db_and_tables,Post,get_async_session
from  contextlib import asynccontextmanager
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from src.images import imagekit
import shutil
import os
import uuid
import tempfile
from src.users import auth_backend,fastapi_users

@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_db_and_tables()
    yield

app = FastAPI(lifespan=lifespan)
app.include_router(fastapi_users.get_auth_router(auth_backend),prefix="/auth/jwt",tags=["auth"])
app.include_router(fastapi_users.get_register_router(UserRead,UserCreate),prefix="/auth",tags=["auth"])
app.include_router(fastapi_users.get_reset_password_router(),prefix="/auth",tags=["auth"])
app.include_router(fastapi_users.get_verify_router(UserRead),prefix="/auth",tags=["auth"])
app.include_router(fastapi_users.get_users_router(UserRead,UserUpdate),prefix="/users",tags=["users"])

@app.post("/upload")
async def upload_file(
    file:UploadFile = File(...),
    caption: str = Form(""),    
    session: AsyncSession = Depends(get_async_session),
):
    temp_file_path = None
    try:
       with tempfile.NamedTemporaryFile(delete=False,suffix=os.path.splitext(file.filename)[1]) as temp_file:
           temp_file_path = temp_file.name
           shutil.copyfileobj(file.file,temp_file)
           upload_result = imagekit.files.upload(
               file=open(temp_file_path, "rb"),
               file_name=file.filename,
               tags=["back-end-fastapi"],
               use_unique_file_name=True,
           )
           if upload_result.url:
               post = Post(
                   caption=caption,
                   url=upload_result.url,
                   file_type="video" if upload_result.file_type == "video" else "image",
                   file_name=upload_result.name,
               )
               session.add(post)
               await session.commit()
               await session.refresh(post)
               return post
           else:
               raise HTTPException(status_code=500,detail="Error uploading file")
    except Exception as e:
        raise e
        

@app.get("/feed")
async def get_feed(
    session: AsyncSession = Depends(get_async_session),
):
   result = await session.execute(select(Post).order_by(Post.created_at.desc()))
   posts = [row[0] for row in result.all()]
   print(posts)
   posts_data = []
   for post in posts:
       posts_data.append({
           "id":post.id,
           "caption":post.caption,
           "url":post.url,
           "file_type":post.file_type,
           "file_name":post.file_name,
           "created_at":post.created_at
           
       })
   return {"result":posts_data}

@app.delete("/post/{post_id}")
async def delete_post(post_id:str,session: AsyncSession = Depends(get_async_session)):
    try:
       post_uuid = uuid.UUID(post_id)
       post = await session.execute(select(Post).where(Post.id == post_uuid))
       post = post.scalars().first()
       if post:
           await session.delete(post)
           await session.commit()
           return {"message":"Post deleted"}
       else:
           raise HTTPException(status_code=404,detail="Post not found")
    except Exception as e:
        raise HTTPException(status_code=500,detail="Error deleting post")