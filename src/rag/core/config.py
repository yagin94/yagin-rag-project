"""Cấu hình hệ thống: YAML theo môi trường + override bằng biến môi trường.

Thứ tự ưu tiên (cao → thấp):

1. Tham số truyền trực tiếp khi khởi tạo ``Settings(...)``
2. Biến môi trường ``RAG__<SECTION>__<KEY>``
3. File ``.env``
4. ``configs/config.yaml`` + ``configs/config.<env>.yaml``
5. Default trong code

Môi trường được chọn bằng ``RAG_ENV`` (mặc định ``dev``). Thư mục config có thể
override bằng ``RAG_CONFIG_DIR``.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit, urlunsplit

import yaml
from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)
from pydantic import (
    ValidationError as PydanticValidationError,
)
from pydantic.fields import FieldInfo
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

from rag.core.constants import (
    DEFAULT_CONFIG_FILENAME,
    ENV_CONFIG_TEMPLATE,
    ENV_NESTED_DELIMITER,
    ENV_PREFIX,
    SUPPORTED_ENVIRONMENTS,
    get_config_dir,
    get_environment_name,
)
from rag.core.exceptions import ConfigurationError

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
LogFormat = Literal["console", "json"]
Environment = Literal["dev", "staging", "prod"]


class _Section(BaseModel):
    """Base cho các section config: immutable và từ chối key lạ."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )


class AppSettings(_Section):
    name: str = Field(default="yagin-rag", min_length=1)
    env: Environment = "dev"
    debug: bool = False
    api_prefix: str = Field(default="/api/v1", pattern=r"^/")
    host: str = "0.0.0.0"  # noqa: S104 - container mặc định bind mọi interface
    port: int = Field(default=8000, ge=1, le=65535)
    workers: int = Field(default=1, ge=1)
    cors_origins: list[str] = Field(default_factory=list)
    request_timeout_seconds: float = Field(default=120.0, gt=0)


class LoggingSettings(_Section):
    level: LogLevel = "INFO"
    format: LogFormat = "console"
    redact_keys: list[str] = Field(default_factory=list)

    @field_validator("level", mode="before")
    @classmethod
    def _normalize_level(cls, value: Any) -> Any:
        return value.upper() if isinstance(value, str) else value


class DatabaseSettings(_Section):
    url: str = Field(
        default="postgresql+asyncpg://rag:rag@localhost:5432/rag",
        min_length=1,
        repr=False,
    )
    pool_size: int = Field(default=10, ge=1)
    max_overflow: int = Field(default=20, ge=0)
    pool_timeout_seconds: float = Field(default=30.0, gt=0)
    echo: bool = False


class RedisSettings(_Section):
    url: str = Field(default="redis://localhost:6379/0", min_length=1, repr=False)
    max_connections: int = Field(default=20, ge=1)


class VectorStoreSettings(_Section):
    provider: Literal["qdrant", "pgvector", "chroma"] = "qdrant"
    collection: str = Field(
        default="yagin_documents",
        min_length=1,
        pattern=r"^[A-Za-z0-9_-]+$",
    )
    url: str = "http://localhost:6333"
    api_key: SecretStr = Field(default_factory=lambda: SecretStr(""))
    prefer_grpc: bool = True
    timeout_seconds: float = Field(default=30.0, gt=0)
    upsert_batch_size: int = Field(default=128, ge=1)


class EmbeddingsSettings(_Section):
    provider: Literal["openai", "sentence_transformer", "bge"] = "openai"
    model: str = Field(default="text-embedding-3-small", min_length=1)
    dimension: int = Field(default=1536, gt=0)
    batch_size: int = Field(default=64, ge=1)
    normalize: bool = True
    cache_enabled: bool = True
    cache_dir: Path = Path("data/cache/embeddings")


class LLMSettings(_Section):
    provider: Literal["openai", "anthropic", "ollama"] = "openai"
    model: str = Field(default="gpt-4o-mini", min_length=1)
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    max_output_tokens: int = Field(default=1024, ge=1)
    timeout_seconds: float = Field(default=60.0, gt=0)
    max_retries: int = Field(default=3, ge=0)
    base_url: str | None = None

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, value: str | None) -> str | None:
        if value is not None and not value.startswith(("http://", "https://")):
            raise ValueError("base_url phải bắt đầu bằng http:// hoặc https://")
        return value


class IngestionSettings(_Section):
    allowed_extensions: list[str] = Field(
        default_factory=lambda: [".pdf", ".html", ".htm", ".md", ".docx", ".txt", ".csv"]
    )
    max_file_size_mb: float = Field(default=50.0, gt=0)
    max_pages: int = Field(default=500, ge=1)
    ocr_enabled: bool = False
    fail_fast: bool = False
    concurrency: int = Field(default=4, ge=1)
    temp_dir: Path = Path("data/processed")

    @field_validator("allowed_extensions")
    @classmethod
    def _normalize_extensions(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        for raw in value:
            extension = raw.strip().lower()
            if not extension:
                continue
            if not extension.startswith("."):
                extension = f".{extension}"
            if extension not in normalized:
                normalized.append(extension)
        if not normalized:
            raise ValueError("allowed_extensions không được rỗng")
        return normalized


class ChunkingSettings(_Section):
    strategy: Literal["recursive", "semantic", "sentence", "table_aware"] = "recursive"
    chunk_size: int = Field(default=800, gt=0)
    chunk_overlap: int = Field(default=120, ge=0)
    min_chunk_size: int = Field(default=80, ge=0)
    keep_tables: bool = True
    keep_code_blocks: bool = True

    @model_validator(mode="after")
    def _validate_sizes(self) -> ChunkingSettings:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap phải nhỏ hơn chunk_size")
        if self.min_chunk_size > self.chunk_size:
            raise ValueError("min_chunk_size phải nhỏ hơn hoặc bằng chunk_size")
        return self


class QueryRewriteSettings(_Section):
    enabled: bool = False
    max_queries: int = Field(default=3, ge=1, le=10)


class RetrievalFilterSettings(_Section):
    tenant_id: str | None = None
    language: str | None = None


class RetrievalSettings(_Section):
    mode: Literal["dense", "sparse", "hybrid"] = "hybrid"
    top_k: int = Field(default=20, ge=1)
    top_n: int = Field(default=6, ge=1)
    dense_weight: float = Field(default=0.6, ge=0.0, le=1.0)
    sparse_weight: float = Field(default=0.4, ge=0.0, le=1.0)
    fusion: Literal["rrf", "weighted"] = "rrf"
    rrf_k: int = Field(default=60, ge=1)
    score_threshold: float = Field(default=0.0, ge=0.0, le=1.0)
    dedupe_by_content_hash: bool = True
    query_rewrite: QueryRewriteSettings = Field(default_factory=QueryRewriteSettings)
    filters: RetrievalFilterSettings = Field(default_factory=RetrievalFilterSettings)

    @model_validator(mode="after")
    def _validate_retrieval(self) -> RetrievalSettings:
        if self.top_n > self.top_k:
            raise ValueError("top_n không được lớn hơn top_k")
        if self.dense_weight + self.sparse_weight <= 0:
            raise ValueError("tổng dense_weight + sparse_weight phải lớn hơn 0")
        return self


class RerankingSettings(_Section):
    enabled: bool = False
    provider: Literal["cross_encoder", "cohere", "llm"] = "cross_encoder"
    model: str = Field(default="BAAI/bge-reranker-v2-m3", min_length=1)
    top_n: int = Field(default=6, ge=1)
    batch_size: int = Field(default=32, ge=1)


class GenerationSettings(_Section):
    prompt_version: str = Field(default="v1", min_length=1)
    max_context_tokens: int = Field(default=6000, ge=1)
    citation_required: bool = True
    low_confidence_on_missing_citation: bool = True
    language: Literal["auto", "vi", "en"] = "auto"
    streaming: bool = True


class EvaluationMetricsSettings(_Section):
    retrieval: list[str] = Field(default_factory=lambda: ["recall_at_k", "mrr", "ndcg_at_k"])
    generation: list[str] = Field(
        default_factory=lambda: [
            "faithfulness",
            "answer_relevancy",
            "context_precision",
            "context_recall",
        ]
    )


class EvaluationSettings(_Section):
    dataset_path: Path = Path("data/eval/dataset.jsonl")
    output_dir: Path = Path("data/eval/reports")
    metrics: EvaluationMetricsSettings = Field(default_factory=EvaluationMetricsSettings)
    k_values: list[int] = Field(default_factory=lambda: [1, 3, 5, 10])

    @field_validator("k_values")
    @classmethod
    def _validate_k_values(cls, value: list[int]) -> list[int]:
        if not value:
            raise ValueError("k_values không được rỗng")
        if any(k <= 0 for k in value):
            raise ValueError("k_values phải là số dương")
        if len(set(value)) != len(value):
            raise ValueError("k_values không được trùng")
        if value != sorted(value):
            raise ValueError("k_values phải được sắp xếp tăng dần")
        return value


class ObservabilitySettings(_Section):
    tracing_enabled: bool = True
    metrics_enabled: bool = True
    service_name: str = Field(default="yagin-rag", min_length=1)
    otlp_endpoint: str = "http://localhost:4317"
    langfuse_enabled: bool = False
    audit_enabled: bool = True


class SecuritySettings(_Section):
    rate_limit_per_minute: int = Field(default=60, ge=1)
    max_query_length: int = Field(default=2000, ge=1)
    allowed_hosts: list[str] = Field(default_factory=lambda: ["*"])
    require_auth: bool = False


def deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """Merge đệ quy hai mapping; giá trị trong ``override`` thắng."""
    result: dict[str, Any] = dict(base)
    for key, value in override.items():
        current = result.get(key)
        if isinstance(current, Mapping) and isinstance(value, Mapping):
            result[key] = deep_merge(current, value)
        else:
            result[key] = value
    return result


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        content = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigurationError(
            f"Không đọc được file cấu hình: {path}",
            details={"path": str(path)},
            cause=exc,
        ) from exc
    except yaml.YAMLError as exc:
        raise ConfigurationError(
            f"File cấu hình không phải YAML hợp lệ: {path}",
            details={"path": str(path)},
            cause=exc,
        ) from exc

    if content is None:
        return {}
    if not isinstance(content, dict):
        raise ConfigurationError(
            f"Nội dung file cấu hình phải là mapping: {path}",
            details={"path": str(path)},
        )
    return content


def load_yaml_config(
    config_dir: Path | None = None,
    environment: str | None = None,
) -> dict[str, Any]:
    """Đọc và merge ``config.yaml`` với ``config.<env>.yaml``."""
    resolved_environment = (environment or get_environment_name()).strip().lower()
    if resolved_environment not in SUPPORTED_ENVIRONMENTS:
        raise ConfigurationError(
            f"Môi trường không hợp lệ: {resolved_environment!r}",
            details={"supported": sorted(SUPPORTED_ENVIRONMENTS)},
        )

    resolved_dir = config_dir or get_config_dir()
    base_path = resolved_dir / DEFAULT_CONFIG_FILENAME
    if not base_path.is_file():
        raise ConfigurationError(
            f"Không tìm thấy file cấu hình: {base_path}",
            details={"path": str(base_path)},
        )

    config = _read_yaml(base_path)
    env_path = resolved_dir / ENV_CONFIG_TEMPLATE.format(environment=resolved_environment)
    if env_path.is_file():
        config = deep_merge(config, _read_yaml(env_path))
    return config


class YamlSettingsSource(PydanticBaseSettingsSource):
    """Nguồn cấu hình đọc từ YAML, ưu tiên thấp hơn env và ``.env``."""

    def __init__(self, settings_cls: type[BaseSettings], data: dict[str, Any]) -> None:
        super().__init__(settings_cls)
        self._data = data

    def get_field_value(
        self,
        field: FieldInfo,
        field_name: str,
    ) -> tuple[Any, str, bool]:
        return self._data.get(field_name), field_name, False

    def __call__(self) -> dict[str, Any]:
        return self._data


class Settings(BaseSettings):
    """Root settings của toàn hệ thống."""

    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_nested_delimiter=ENV_NESTED_DELIMITER,
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        validate_default=True,
        frozen=True,
    )

    app: AppSettings = Field(default_factory=AppSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    vectorstore: VectorStoreSettings = Field(default_factory=VectorStoreSettings)
    embeddings: EmbeddingsSettings = Field(default_factory=EmbeddingsSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    ingestion: IngestionSettings = Field(default_factory=IngestionSettings)
    chunking: ChunkingSettings = Field(default_factory=ChunkingSettings)
    retrieval: RetrievalSettings = Field(default_factory=RetrievalSettings)
    reranking: RerankingSettings = Field(default_factory=RerankingSettings)
    generation: GenerationSettings = Field(default_factory=GenerationSettings)
    evaluation: EvaluationSettings = Field(default_factory=EvaluationSettings)
    observability: ObservabilitySettings = Field(default_factory=ObservabilitySettings)
    security: SecuritySettings = Field(default_factory=SecuritySettings)

    # Secret lấy trực tiếp từ biến môi trường chuẩn của provider.
    openai_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("OPENAI_API_KEY"),
    )
    anthropic_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("ANTHROPIC_API_KEY"),
    )
    cohere_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("COHERE_API_KEY"),
    )
    langfuse_public_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("LANGFUSE_PUBLIC_KEY"),
    )
    langfuse_secret_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("LANGFUSE_SECRET_KEY"),
    )
    jwt_secret: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("JWT_SECRET"),
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        yaml_source = YamlSettingsSource(settings_cls, load_yaml_config())
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            yaml_source,
            file_secret_settings,
        )

    @property
    def is_production(self) -> bool:
        return self.app.env == "prod"

    @property
    def config_dir(self) -> Path:
        return get_config_dir()

    def safe_dump(self) -> dict[str, Any]:
        """Dump config với secret đã được mask, an toàn để log."""
        data = self.model_dump(mode="json")
        data["database"]["url"] = _mask_url_password(str(self.database.url))
        data["redis"]["url"] = _mask_url_password(str(self.redis.url))
        return data


def _mask_url_password(url: str) -> str:
    """Che dấu password trong URL kết nối (DB/Redis)."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return "***"

    if parts.password is None:
        return url

    host = parts.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    netloc = f"{parts.username or ''}:***@{host}"
    if port is not None:
        netloc = f"{netloc}:{port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def _format_validation_errors(exc: PydanticValidationError) -> list[dict[str, Any]]:
    # Chỉ giữ type/loc/msg: không trả input để tránh lộ secret.
    return [
        {"type": error["type"], "loc": list(error["loc"]), "msg": error["msg"]}
        for error in exc.errors(include_url=False)
    ]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load settings một lần và cache lại cho toàn process."""
    try:
        return Settings()
    except PydanticValidationError as exc:
        raise ConfigurationError(
            "Cấu hình không hợp lệ. Kiểm tra configs/config.yaml và biến môi trường.",
            details={"errors": _format_validation_errors(exc)},
            cause=exc,
        ) from exc


def reload_settings() -> Settings:
    """Xoá cache và load lại settings (dùng cho test hoặc SIGHUP)."""
    get_settings.cache_clear()
    return get_settings()


__all__ = [
    "AppSettings",
    "ChunkingSettings",
    "DatabaseSettings",
    "EmbeddingsSettings",
    "EvaluationMetricsSettings",
    "EvaluationSettings",
    "GenerationSettings",
    "IngestionSettings",
    "LLMSettings",
    "LoggingSettings",
    "ObservabilitySettings",
    "QueryRewriteSettings",
    "RedisSettings",
    "RerankingSettings",
    "RetrievalFilterSettings",
    "RetrievalSettings",
    "SecuritySettings",
    "Settings",
    "VectorStoreSettings",
    "YamlSettingsSource",
    "deep_merge",
    "get_settings",
    "load_yaml_config",
    "reload_settings",
]
