import redis
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
redis_client: redis.Redis | None = None


def init_redis(redis_url: str) -> redis.Redis | None:
    global redis_client
    try:
        client = redis.Redis.from_url(redis_url, decode_responses=True)
        client.ping()  # Verifica la conexión con Redis
        redis_client = client
    except redis.RedisError:
        redis_client = None
    return redis_client