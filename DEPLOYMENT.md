# Deployment Guide

## 1. Concept: Link vs. File
You asked whether to send a "Link" or a "Zip File".
**The Answer is: A Link.**

-   **Why?** If you send a zip file, every employee needs to install Python, Streamlit, and dependencies. This is impossible for non-technical staff.
-   **How?** You run the app on a central server (or a dedicated PC in the office), and everyone else accesses it via their browser using a URL.

## 2. How to Deploy (Simplest Method: Local Network)
If you are in the same office network (Wi-Fi/LAN), you can host it on your computer.

1.  **Run the App**:
    Open your terminal and run:
    ```bash
    streamlit run app.py
    ```

2.  **Find the Network URL**:
    Streamlit will print something like:
    ```
    Network URL: http://192.168.1.5:8501
    ```

3.  **Share the Link**:
    Send `http://192.168.1.5:8501` to your colleagues. They can open it on their phones or laptops.

    *Note: Your computer must stay ON for the link to work.*

## 3. How to Deploy (Professional Method: Cloud)
For permanent access (24/7), use a cloud service.

### Option A: Streamlit Community Cloud (Free)
1.  Push your code to GitHub.
2.  Sign up at [share.streamlit.io](https://share.streamlit.io).
3.  Connect your GitHub repo.
4.  Click "Deploy".
5.  You get a permanent link like `https://my-asset-app.streamlit.app`.

### Option B: Docker (For IT Dept)
If your company has an IT team, give them this `Dockerfile`:

```dockerfile
FROM python:3.9-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

EXPOSE 8501

CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0"]
```

## 4. Roles & Security
-   **Employees**: They just see the "Registration" page. They don't need passwords.
-   **Finance/Admin**: They click "Finance/Admin Dashboard" and enter the password (`admin`).

## 5. Production Readiness Checklist (Important!)
Before you use this in a real company for a long time, consider these points:

### 🔒 Security
-   **Password**: The current password (`admin`) is hardcoded. In production, use Environment Variables (e.g., `os.getenv('ADMIN_PASSWORD')`) so it's not visible in the code.
-   **HTTPS**: If deploying on the web, ensure you use HTTPS to encrypt data (Streamlit Cloud handles this automatically).

### 💾 Data Safety
-   **Backup**: The data is in `assets.db`. You MUST back up this file regularly. If the server crashes and this file is lost, all data is gone.
-   **Concurrency**: SQLite is great for light usage. If 10+ people submit assets *at the exact same second*, it might lock. For high traffic, upgrade to PostgreSQL or MySQL.

### 📸 Images
-   **Storage**: Images are saved in the `uploads/` folder. Ensure this folder is backed up too.
-   **Cleanup**: Currently, images are never deleted. You might want a script to archive old images after a year.

## 6. Remote Testing (How to share with someone outside your network)
If your client/tester is not in your office Wi-Fi, you have two simple options:

### Option A: ngrok (Fastest, Temporary)
This creates a "tunnel" from your laptop to the internet.
1.  **Install**: `brew install ngrok/ngrok/ngrok`
2.  **Sign Up**: Go to [ngrok.com](https://ngrok.com), sign up, and get your "Authtoken".
3.  **Connect**: Run `ngrok config add-authtoken <YOUR_TOKEN>`
4.  **Run**: In a new terminal window, run:
    ```bash
    ngrok http 8501
    ```
5.  **Share**: Copy the `https://xxxx-xxxx.ngrok-free.app` link and send it to her.
    *   *Note: The link stops working when you close your laptop.*

### Option B: Streamlit Community Cloud (Stable, Permanent)
This is better if you want her to test for a few days.
1.  Create a GitHub account and upload your files (`app.py`, `requirements.txt`).
2.  Go to [share.streamlit.io](https://share.streamlit.io).
3.  Click "New App" -> Select your GitHub repo.
4.  Click "Deploy".
5.  Send her the permanent link (e.g., `https://your-app.streamlit.app`).
