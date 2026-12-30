#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import requests
import json
from datetime import datetime

def upload_to_github():
    """上传分析文件到GitHub"""
    
    # GitHub配置
    repo = "rgck1/ai-archive"
    branch = "main"
    
    # 从文件读取token
    try:
        with open('D:/Software/gh_token.txt', 'r') as f:
            token = f.read().strip()
    except:
        print("无法读取GitHub token")
        return False
    
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json"
    }
    
    # 要上传的文件
    files = [
        "ETF组合宝_纳指ETF择时_策略还原分析.md",
        "nasdaq_events_transcribed.csv",
        "nasdaq_timing_analysis.py",
        "nasdaq_image_analysis.py",
        "nasdaq_manual_analysis.py",
        "荣港_纳指ETF择时_初步分析.md"
    ]
    
    # 目标路径
    target_path = "task-archives/nasdaq-etf-timing-analysis/"
    
    success_count = 0
    
    for file_path in files:
        if os.path.exists(file_path):
            try:
                # 读取文件内容
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                # 计算SHA
                import hashlib
                sha = hashlib.sha256(content.encode('utf-8')).hexdigest()
                
                # 检查文件是否已存在
                check_url = f"https://api.github.com/repos/{repo}/contents/{target_path}{file_path}"
                response = requests.get(check_url, headers=headers)
                
                # Base64编码内容
                import base64
                content_base64 = base64.b64encode(content.encode('utf-8')).decode('utf-8')
                
                if response.status_code == 200:
                    # 文件存在，更新
                    data = {
                        "message": f"Update {file_path}",
                        "content": content_base64,
                        "sha": response.json()["sha"],
                        "branch": branch
                    }
                else:
                    # 文件不存在，创建
                    data = {
                        "message": f"Create {file_path}",
                        "content": content_base64,
                        "branch": branch
                    }
                
                # 上传文件
                upload_url = f"https://api.github.com/repos/{repo}/contents/{target_path}{file_path}"
                response = requests.put(upload_url, headers=headers, json=data)
                
                if response.status_code in [200, 201]:
                    print(f"✓ 成功上传: {file_path}")
                    success_count += 1
                else:
                    print(f"✗ 上传失败: {file_path} - {response.status_code}")
                    print(f"  错误信息: {response.text}")
                    
            except Exception as e:
                print(f"✗ 处理文件 {file_path} 时出错: {e}")
        else:
            print(f"文件不存在: {file_path}")
    
    print(f"\n上传完成: {success_count}/{len(files)} 个文件成功上传")
    return success_count == len(files)

if __name__ == "__main__":
    upload_to_github()