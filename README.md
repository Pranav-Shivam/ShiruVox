# ShiruVox

## Backend

    cd backend
    cp .env.example .env   # edit DATABASE_URL if your local Postgres differs
    pip install -e ".[dev]"
    python -m migrations.apply
    pytest
    uvicorn main:app --reload

## Frontend

    cd frontend
    npm install
    npm run dev
    npm run test
