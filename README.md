# Local RAG Agent 📄

一个基于 **LangChain** 的轻量本地文档助手，支持 **RAG（检索增强生成）+ 工具调用（Tool Calling）**，前后端分离架构。

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端框架 | FastAPI + Uvicorn |
| LLM 运行时 | Ollama（本地运行） |
| LLM 库 | LangChain（RAG + Agent + Tools） |
| 向量数据库 | ChromaDB（嵌入式） |
| 嵌入模型 | Ollama Embeddings（nomic-embed-text） |
| 前端 | React 18 + TypeScript + Vite |
| UI | Tailwind CSS + Lucide Icons |
| 流式传输 | Server-Sent Events (SSE) |

## 快速开始

### 前置条件

1. **Python 3.10+** 和 **Node.js 18+**
2. **Ollama** 已安装并运行：https://ollama.com

### 1. 拉取所需模型

```bash
# 拉取 LLM 模型（推荐 qwen3 或 llama3.2）
ollama pull qwen3:latest

# 拉取嵌入模型
ollama pull nomic-embed-text:latest
```

### 2. 启动后端

```bash
cd backend

# 创建虚拟环境
python -m venv venv

# 激活虚拟环境
# Windows:
source venv/Scripts/activate
# macOS/Linux:
source venv/bin/activate

# 安装依赖（清华镜像源加速）
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 启动后端服务
cd app && uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

后端启动后访问 http://localhost:8000/docs 查看 API 文档。

### 3. 启动前端

```bash
cd frontend

# 安装依赖
npm install

# 启动开发服务器
npm run dev
```

前端启动后访问 http://localhost:5173

## 功能特性

### 📚 文档管理
- 支持文件类型：PDF、TXT、Markdown、CSV、DOCX
- 拖拽上传或点击选择
- 自动分块（Chunking）和向量嵌入
- 文档列表查看和删除

### 💬 智能对话
- 基于上传文档的 RAG 问答
- SSE 流式响应，实时显示
- 自动检索相关文档片段
- 显示引用来源

### 🔧 工具调用
- **文档搜索**：在已上传文档中搜索
- **计算器**：数学表达式计算
- **网络搜索**（可选）：DuckDuckGo 搜索

### ⚙️ 配置面板
- Ollama 连接地址和模型设置
- 分块参数（chunk_size、chunk_overlap）
- 生成参数（temperature、max_tokens）

## 项目结构

```
local-rag-agent/
├── plan.md                 # 实现计划
├── README.md               # 本文件
├── backend/
│   ├── app/
│   │   ├── main.py         # FastAPI 入口
│   │   ├── config.py       # 配置管理
│   │   ├── api/            # API 路由
│   │   │   ├── documents.py
│   │   │   ├── chat.py
│   │   │   └── tools.py
│   │   ├── core/           # 核心逻辑
│   │   │   ├── rag_chain.py
│   │   │   ├── agent.py
│   │   │   ├── embeddings.py
│   │   │   ├── vector_store.py
│   │   │   └── document_loader.py
│   │   ├── models/         # Pydantic 模型
│   │   └── tools/          # Agent 工具
│   │       ├── builtin.py
│   │       └── registry.py
│   ├── data/               # 数据存储
│   ├── requirements.txt
│   └── .env.example
└── frontend/
    └── src/
        ├── api/client.ts   # API 客户端
        ├── components/     # React 组件
        │   ├── Layout.tsx
        │   ├── Sidebar.tsx
        │   ├── ChatWindow.tsx
        │   ├── ChatInput.tsx
        │   ├── MessageBubble.tsx
        │   ├── ToolCallCard.tsx
        │   ├── DocumentPanel.tsx
        │   └── SettingsPanel.tsx
        ├── hooks/          # 自定义 Hooks
        │   ├── useChat.ts
        │   └── useDocuments.ts
        ├── contexts/       # 状态管理
        └── types/          # TypeScript 类型
```

## API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/documents/upload` | 上传文档 |
| `GET` | `/api/documents` | 文档列表 |
| `DELETE` | `/api/documents/{id}` | 删除文档 |
| `POST` | `/api/chat/send` | 发送消息（SSE 流式） |
| `GET` | `/api/chat/history` | 聊天历史 |
| `DELETE` | `/api/chat/history` | 清除历史 |
| `GET` | `/api/tools` | 工具列表 |
| `GET` | `/api/settings` | 获取设置 |
| `PUT` | `/api/settings` | 更新设置 |
