không chỉnh sửa file này :

Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass  

dev luu y : có folder vinh-test-dont-care nằm ở máy local của dev


===== run client react typeScript
cd client
npm i
yarn dev

===== run server Python fastAPI
vào trong folder server tạo folder __USER_UPLOAD_PDF
cd server
python -m venv myven
myven\Scripts\Activate.ps1
.\myven\Scripts\python.exe -m pip install -r requirements.txt
.\myven\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-server-header
