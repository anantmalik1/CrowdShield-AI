"""Zero-latency hybrid AI Tactical Action Advisor with optional Groq/OpenAI LLM enrichment."""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx

logger = logging.getLogger(__name__)


class TacticalAdvisor:
    """Generates actionable 1-sentence tactical response plans with 0ms rule-based default and optional LLM enrichment."""

    def __init__(self, llm_cooldown_seconds: float = 15.0) -> None:
        self.llm_cooldown_seconds = llm_cooldown_seconds
        self._lock = threading.Lock()
        self._cache: Dict[str, Tuple[float, str, str]] = {}
        self._in_flight: set[str] = set()

    @staticmethod
    def _pick_alternate_zone(zones: List[Dict[str, Any]], dominant_zone: Optional[str]) -> str:
        candidates = [
            z for z in zones
            if z.get("name") and z.get("name") != dominant_zone and z.get("status") == "NORMAL"
        ]
        if candidates:
            best = min(candidates, key=lambda z: float(z.get("density_ppm2", 0.0)))
            return str(best["name"])
        return "West/East Bypass Corridor"

    def generate_rule_based(
        self,
        *,
        camera_name: str,
        risk_level: str,
        risk_score: float,
        dominant_zone: Optional[str],
        max_density_ppm2: float,
        angular_entropy: float,
        counterflow_score: float,
        compression_score: float,
        person_count: int,
        medical_emergency: bool = False,
        fallen_count: int = 0,
        zones: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        zone = dominant_zone or "Primary Concourse"
        alt_zone = self._pick_alternate_zone(zones or [], dominant_zone)

        if medical_emergency or fallen_count > 0:
            return (
                f"MEDICAL EMERGENCY at {zone} ({fallen_count or 1} person down, {person_count} pax nearby): "
                f"dispatch first-aid responders immediately, establish a 3m safety perimeter, and divert crowd flow via {alt_zone}."
            )

        if risk_level == "CRITICAL":
            if compression_score >= 65.0 or max_density_ppm2 >= 3.0:
                return (
                    f"Bottleneck surge at {zone} ({max_density_ppm2:.1f} p/m2, risk {risk_score:.0f}%): "
                    f"immediately open emergency bypass gates and divert incoming flow via {alt_zone}."
                )
            return (
                f"Critical crowd turbulence at {zone} (entropy {angular_entropy * 100:.0f}%, risk {risk_score:.0f}%): "
                f"halt inbound entry turnstiles and deploy marshals to clear {alt_zone}."
            )

        if risk_level == "HIGH":
            if counterflow_score >= 55.0 or angular_entropy >= 0.65:
                return (
                    f"Severe counter-flow collision at {zone} (entropy {angular_entropy * 100:.0f}%): "
                    f"deploy crowd marshals to enforce one-way lane barriers and open {alt_zone}."
                )
            return (
                f"High density escalation at {zone} ({max_density_ppm2:.1f} p/m2): "
                f"throttle upstream access gates and redirect foot traffic toward {alt_zone}."
            )

        if risk_level == "ELEVATED":
            return (
                f"Rising crowd density at {zone} ({max_density_ppm2:.1f} p/m2): "
                f"pre-position marshals at entry chutes and prepare {alt_zone} for overflow diversion."
            )

        return (
            f"Normal laminar circulation at {camera_name} ({person_count} pax, {max_density_ppm2:.2f} p/m2): "
            "maintain standard observation cadence."
        )

    def _schedule_llm_enrichment(self, cache_key: str, context_prompt: str) -> None:
        groq_key = os.getenv("GROQ_API_KEY", "").strip()
        openai_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not groq_key and not openai_key:
            return

        with self._lock:
            if cache_key in self._in_flight:
                return
            self._in_flight.add(cache_key)

        def _worker() -> None:
            try:
                if groq_key:
                    url = "https://api.groq.com/openai/v1/chat/completions"
                    headers = {"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"}
                    model = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
                else:
                    url = "https://api.openai.com/v1/chat/completions"
                    headers = {"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"}
                    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

                payload = {
                    "model": model,
                    "temperature": 0.2,
                    "max_tokens": 75,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are a stadium/transit crowd-safety tactical AI. "
                                "Reply with ONE concise, actionable imperative sentence (max 28 words)."
                            ),
                        },
                        {"role": "user", "content": context_prompt},
                    ],
                }
                with httpx.Client(timeout=2.5) as client:
                    resp = client.post(url, headers=headers, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    text = str(data["choices"][0]["message"]["content"]).strip().replace("\n", " ")
                    if text:
                        with self._lock:
                            self._cache[cache_key] = (time.monotonic(), cache_key, text)
            except Exception as exc:
                logger.debug("Optional LLM tactical enrichment skipped: %s", exc)
            finally:
                with self._lock:
                    self._in_flight.discard(cache_key)

        threading.Thread(target=_worker, daemon=True, name="TacticalLLM").start()

    def advise(
        self,
        *,
        camera_id: str,
        camera_name: str,
        risk_level: str,
        risk_score: float,
        dominant_zone: Optional[str],
        max_density_ppm2: float,
        angular_entropy: float,
        counterflow_score: float,
        compression_score: float,
        person_count: int,
        medical_emergency: bool = False,
        fallen_count: int = 0,
        zones: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        rule_plan = self.generate_rule_based(
            camera_name=camera_name,
            risk_level=risk_level,
            risk_score=risk_score,
            dominant_zone=dominant_zone,
            max_density_ppm2=max_density_ppm2,
            angular_entropy=angular_entropy,
            counterflow_score=counterflow_score,
            compression_score=compression_score,
            person_count=person_count,
            medical_emergency=medical_emergency,
            fallen_count=fallen_count,
            zones=zones,
        )

        # Optional non-blocking LLM enrichment only for ELEVATED/HIGH/CRITICAL when key is configured
        if risk_level in ("ELEVATED", "HIGH", "CRITICAL") or medical_emergency:
            has_llm = bool(os.getenv("GROQ_API_KEY", "").strip() or os.getenv("OPENAI_API_KEY", "").strip())
            if has_llm:
                state_sig = f"{camera_id}:{risk_level}:{'MED' if medical_emergency else 'CROWD'}"
                now = time.monotonic()
                with self._lock:
                    cached = self._cache.get(state_sig)
                if cached and (now - cached[0]) < self.llm_cooldown_seconds:
                    return cached[2]
                prompt = (
                    f"Camera={camera_name}, Zone={dominant_zone or 'Concourse'}, Risk={risk_score:.0f}% ({risk_level}), "
                    f"Density={max_density_ppm2:.2f} p/m2, Pax={person_count}, Entropy={angular_entropy:.2f}, "
                    f"Counterflow={counterflow_score:.0f}%, Fallen={fallen_count}. Give 1 tactical action."
                )
                self._schedule_llm_enrichment(state_sig, prompt)
                if cached:
                    return cached[2]

        return rule_plan
