"""Pydantic request and response schemas."""

from .dataset import (
    DatasetInfoResponse,
    DatasetColumnInfo,
    DatasetSummary,
    DatasetUploadResponse,
    DatasetItem,
    DatasetListResponse,
    DatasetDetailResponse,
    OceanObservationItem,
    BiodiversityObservationItem,
    DatasetObservationsResponse,
)
from .entity import (
    TaxonomyVerificationRequest,
    TaxonomyVerificationResponse,
    EntityResolutionRequest,
    EntityResolutionResponse,
    MarineEntityItem,
    MarineEntityListResponse,
    MarineEntityDetailResponse,
)
from .match import (
    EntityMatchItem,
    EntityMatchListResponse,
    EntityMatchDetailResponse,
)
from .search import (
    SearchResultItem,
    SearchResponse,
)
from .user import (
    UserRegister,
    UserLogin,
    UserResponse,
    AuthTokenResponse,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    ChangePasswordRequest,
)

__all__ = [
    "DatasetInfoResponse",
    "DatasetColumnInfo",
    "DatasetSummary",
    "DatasetUploadResponse",
    "DatasetItem",
    "DatasetListResponse",
    "DatasetDetailResponse",
    "OceanObservationItem",
    "BiodiversityObservationItem",
    "DatasetObservationsResponse",
    "TaxonomyVerificationRequest",
    "TaxonomyVerificationResponse",
    "EntityResolutionRequest",
    "EntityResolutionResponse",
    "MarineEntityItem",
    "MarineEntityListResponse",
    "MarineEntityDetailResponse",
    "EntityMatchItem",
    "EntityMatchListResponse",
    "EntityMatchDetailResponse",
    "SearchResultItem",
    "SearchResponse",
    "UserRegister",
    "UserLogin",
    "UserResponse",
    "AuthTokenResponse",
    "ForgotPasswordRequest",
    "ResetPasswordRequest",
    "ChangePasswordRequest",
]

