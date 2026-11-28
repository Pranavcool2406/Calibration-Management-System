# from datetime import datetime
# from app import create_app

# app = create_app()

# @app.context_processor
# def inject_now():
#     return {'now': datetime.utcnow()}


# if __name__ == '__main__':
#     app.run(debug=True, host='0.0.0.0', port=5002)

from waitress import serve
from app import create_app

app = create_app()

if __name__ == '__main__':
    #app.run(debug=True, host='0.0.0.0', port=5000)
    serve(
    app,
    host="127.0.0.1",
    port=8000,
    threads=16
)   