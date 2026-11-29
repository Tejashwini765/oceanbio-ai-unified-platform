"""World Register of Marine Species (WoRMS) taxonomic verification service.

Queries the official WoRMS REST API (AphiaRecordsByName) to validate species names,
retrieve accepted canonical names, AphiaIDs, and taxonomic ranks.

Design Principles:
- Treated as optional/fallback verification.
- Non-blocking to the core pipeline: timeouts, connection errors, and HTTP 503s
  gracefully resolve to 'UNAVAILABLE' and are NEVER misinterpreted as 'NOT_FOUND'.
- No aggressive retry loops.
"""

from typing import Any, Dict, Optional
import urllib.parse
import requests

from app.core.logging import setup_logger

logger = setup_logger(__name__)


def verify_species_worms(
    species_name: str,
    timeout: int = 6,
) -> Dict[str, Any]:
    """Queries WoRMS REST API to verify a species name.

    Endpoint used:
    https://www.marinespecies.org/rest/AphiaRecordsByName/{name}

    Args:
        species_name: Species binomial or query name.
        timeout: Network timeout in seconds (default: 6s).

    Returns:
        Dict[str, Any]: Structured record containing:
            - input_name (str): Original query.
            - aphia_id (Optional[int]): WoRMS AphiaID.
            - scientific_name (Optional[str]): Registered scientific name.
            - accepted_name (Optional[str]): Valid/accepted species name.
            - status (Optional[str]): Status (e.g. 'accepted', 'unaccepted', 'synonym').
            - rank (Optional[str]): Taxonomic rank (e.g. 'Species', 'Genus').
            - match_type (Optional[str]): Match type returned by WoRMS.
            - verification_status (str): One of:
                * 'VERIFIED': Record found in WoRMS registry.
                * 'NOT_FOUND': Successfully queried, but species not present (HTTP 204).
                * 'UNAVAILABLE': Service failure, timeout, 503, or network error.
            - error_message (Optional[str]): Description of network/API error if unavailable.
    """
    cleaned_name = species_name.strip() if isinstance(species_name, str) else ""

    result_template = {
        "input_name": species_name,
        "aphia_id": None,
        "scientific_name": None,
        "accepted_name": None,
        "status": None,
        "rank": None,
        "match_type": None,
        "verification_status": "UNAVAILABLE",
        "error_message": None,
    }

    if not cleaned_name:
        result_template["verification_status"] = "NOT_FOUND"
        result_template["error_message"] = "Empty species name provided."
        return result_template

    encoded_name = urllib.parse.quote(cleaned_name)
    url = f"https://www.marinespecies.org/rest/AphiaRecordsByName/{encoded_name}"
    headers = {"Accept": "application/json", "User-Agent": "OceanBio-AI-Platform/1.0"}

    try:
        response = requests.get(url, headers=headers, timeout=timeout)

        # HTTP 204 No Content -> Species legitimately not found in WoRMS
        if response.status_code == 204:
            result_template["verification_status"] = "NOT_FOUND"
            return result_template

        # HTTP 200 OK -> Species record found
        if response.status_code == 200:
            records = response.json()
            if isinstance(records, list) and len(records) > 0:
                top_record = records[0]
                result_template["aphia_id"] = top_record.get("AphiaID")
                result_template["scientific_name"] = top_record.get("scientificname")
                result_template["accepted_name"] = top_record.get("valid_name") or top_record.get("scientificname")
                result_template["status"] = top_record.get("status")
                result_template["rank"] = top_record.get("rank")
                result_template["match_type"] = top_record.get("match_type")
                result_template["verification_status"] = "VERIFIED"
                return result_template
            else:
                result_template["verification_status"] = "NOT_FOUND"
                return result_template

        # Server-side degradation (e.g. 503 Service Unavailable, 500, 429)
        result_template["verification_status"] = "UNAVAILABLE"
        result_template["error_message"] = (
            f"WoRMS API responded with HTTP {response.status_code}. "
            "Service temporarily unavailable."
        )
        logger.warning(
            "WoRMS verification unavailable for '%s': HTTP %d",
            cleaned_name,
            response.status_code,
        )
        return result_template

    except requests.exceptions.Timeout as err:
        logger.warning("WoRMS verification timed out for '%s': %s", cleaned_name, err)
        result_template["verification_status"] = "UNAVAILABLE"
        result_template["error_message"] = f"WoRMS request timed out after {timeout}s."
        return result_template

    except requests.exceptions.ConnectionError as err:
        logger.warning("WoRMS connection error for '%s': %s", cleaned_name, err)
        result_template["verification_status"] = "UNAVAILABLE"
        result_template["error_message"] = "Network connection to WoRMS service failed."
        return result_template

    except Exception as err:
        logger.warning("WoRMS verification unexpected error for '%s': %s", cleaned_name, err)
        result_template["verification_status"] = "UNAVAILABLE"
        result_template["error_message"] = f"Unexpected WoRMS error: {str(err)}"
        return result_template


class WoRMSVerifier:
    """Service wrapper for WoRMS registry validation with local taxonomy reference dataset support."""

    def __init__(self, timeout: int = 6, use_local_reference: bool = True) -> None:
        """Initializes the WoRMS verifier.

        Args:
            timeout: HTTP request timeout in seconds.
            use_local_reference: Whether to check local taxonomy reference dataset before remote API (default True).
        """
        self.timeout = timeout
        self.use_local_reference = use_local_reference
        self._local_cache: Optional[Dict[str, int]] = None

    def _get_local_cache(self) -> Dict[str, int]:
        """Lazily loads local taxonomy reference dataset into memory."""
        if self._local_cache is None:
            self._local_cache = {}
            if self.use_local_reference:
                try:
                    from app.taxonomy.reference_loader import load_and_standardize_reference_data
                    records = load_and_standardize_reference_data()
                    for rec in records:
                        self._local_cache[rec["ScientificName"].strip().lower()] = rec["AphiaID"]
                except Exception as exc:
                    logger.warning("Could not pre-load local taxonomy reference cache: %s", exc)
        return self._local_cache

    def verify_species_name(self, scientific_name: str) -> Dict[str, Any]:
        """Validates a marine taxon using local taxonomy reference first, then WoRMS API."""
        cleaned = scientific_name.strip() if isinstance(scientific_name, str) else ""
        if not cleaned:
            return {
                "input_name": scientific_name,
                "aphia_id": None,
                "scientific_name": None,
                "accepted_name": None,
                "status": None,
                "rank": None,
                "match_type": None,
                "verification_status": "NOT_FOUND",
                "error_message": "Empty species name provided.",
            }

        # 1. Authoritative local reference lookup (exact AphiaID, deterministic, offline-capable)
        if self.use_local_reference:
            cache = self._get_local_cache()
            clean_lower = cleaned.lower()
            if clean_lower in cache:
                aphia_id = cache[clean_lower]
                return {
                    "input_name": scientific_name,
                    "aphia_id": aphia_id,
                    "scientific_name": cleaned,
                    "accepted_name": cleaned,
                    "status": "accepted",
                    "rank": "Species",
                    "match_type": "exact_local_reference",
                    "verification_status": "VERIFIED",
                    "error_message": None,
                }

        # 2. Remote WoRMS REST API fallback
        return verify_species_worms(scientific_name, timeout=self.timeout)

    def verify_aphia_id(self, aphia_id: int) -> Dict[str, Any]:
        """Queries WoRMS record by AphiaID."""
        url = f"https://www.marinespecies.org/rest/AphiaRecordByAphiaID/{aphia_id}"
        headers = {"Accept": "application/json", "User-Agent": "OceanBio-AI-Platform/1.0"}
        try:
            resp = requests.get(url, headers=headers, timeout=self.timeout)
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "aphia_id": data.get("AphiaID"),
                    "scientific_name": data.get("scientificname"),
                    "accepted_name": data.get("valid_name"),
                    "accepted_aphia_id": data.get("valid_AphiaID"),
                    "status": data.get("status"),
                    "rank": data.get("rank"),
                    "authority": data.get("authority"),
                    "verification_status": "VERIFIED",
                }
            elif resp.status_code == 204:
                return {"verification_status": "NOT_FOUND", "aphia_id": aphia_id}
            else:
                return {"verification_status": "UNAVAILABLE", "aphia_id": aphia_id}
        except Exception as e:
            return {"verification_status": "UNAVAILABLE", "error": str(e), "aphia_id": aphia_id}

    def check_taxonomic_concordance(
        self,
        name_1: str,
        name_2: str,
        aphia_id_1: Optional[int] = None,
        aphia_id_2: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Evaluates taxonomic relationship between two names without assuming different IDs = different species."""
        # Check local cache first
        cache = self._get_local_cache()
        id1 = aphia_id_1 or cache.get(name_1.strip().lower())
        id2 = aphia_id_2 or cache.get(name_2.strip().lower())

        if id1 and id2:
            if id1 == id2:
                return {
                    "status": "SAME",
                    "relationship": "IDENTICAL_APHIA_ID",
                    "explanation": f"Both taxa share identical AphiaID {id1} in the reference catalog.",
                    "aphia_id_1": id1,
                    "aphia_id_2": id2,
                }
            else:
                # Query WoRMS valid_AphiaID if available to check synonymy
                v1 = self.verify_aphia_id(id1) if id1 else {}
                v2 = self.verify_aphia_id(id2) if id2 else {}
                valid1 = v1.get("accepted_aphia_id") or id1
                valid2 = v2.get("accepted_aphia_id") or id2

                if valid1 and valid2 and valid1 == valid2:
                    return {
                        "status": "SAME",
                        "relationship": "SYNONYM_RESOLVED",
                        "explanation": f"AphiaIDs {id1} and {id2} resolve to the same accepted taxon (Valid AphiaID {valid1}).",
                        "aphia_id_1": id1,
                        "aphia_id_2": id2,
                        "accepted_aphia_id": valid1,
                    }

                return {
                    "status": "CONFLICTING",
                    "relationship": "DISTINCT_TAXA",
                    "explanation": (
                        f"AphiaID {id1} ({v1.get('scientific_name') or name_1}) and AphiaID {id2} ({v2.get('scientific_name') or name_2}) "
                        "are registered as distinct accepted taxa in the registry. Researcher review recommended."
                    ),
                    "aphia_id_1": id1,
                    "aphia_id_2": id2,
                }

        return {
            "status": "UNVERIFIED",
            "relationship": "INSUFFICIENT_DATA",
            "explanation": "Authoritative AphiaID unavailable for one or both candidate taxa. No synonymies fabricated.",
            "aphia_id_1": id1,
            "aphia_id_2": id2,
        }
