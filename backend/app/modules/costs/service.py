"""Domain service orchestrating CSV ingestion, deduplication, FX snapshotting, and cost queries.

Authoritative specification: docs/system-design.md v2.0.0 (§12.1, §12.2, §16, §18.1).
"""

import csv
import hashlib
import io
import json
import logging
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ValidationError
from app.modules.auth.models import Organization
from app.modules.auth.repository import AuthRepository
from app.modules.base import BaseService
from app.modules.costs.models import (
    CloudAccount,
    CostRecord,
    ExchangeRate,
    IngestionBatch,
    IngestionRowError,
)
from app.modules.costs.repository import CostRepository
from app.modules.costs.schemas import (
    CsvIngestResponse,
    DeleteIngestionBatchResponse,
    IngestionRowErrorResponse,
)

logger = logging.getLogger("app.modules.costs.service")

MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB
REQUIRED_CSV_COLUMNS = {
    "billing_date",
    "service_name",
    "resource_id",
    "original_cost_amount",
    "original_currency",
}


class CostService(BaseService):
    """Business logic coordinator for cost ingestion, validation, and analytics."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)
        self.repository = CostRepository(session)
        self.auth_repository = AuthRepository(session)

    async def ingest_csv(
        self,
        file_bytes: bytes,
        filename: str,
        organization: Organization,
        user_id: uuid.UUID,
        default_cloud_account_id: uuid.UUID | None = None,
        client_ip: str | None = None,
        user_agent: str | None = None,
    ) -> CsvIngestResponse:
        """Parse, validate, deduplicate, and atomically persist cost records from CSV."""
        # 1. File size validation
        if len(file_bytes) > MAX_FILE_SIZE_BYTES:
            raise ValidationError(
                f"File size exceeds maximum permitted limit of {MAX_FILE_SIZE_BYTES // (1024 * 1024)}MB."
            )

        if not filename.lower().endswith((".csv", ".txt")):
            raise ValidationError("Invalid file format. Uploaded file must have a .csv extension.")

        # 2. Decode CSV content handling UTF-8 and UTF-8-BOM
        try:
            content_str = file_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ValidationError("File encoding is invalid. Please upload a valid UTF-8 encoded CSV file.")

        csv_stream = io.StringIO(content_str)
        reader = csv.DictReader(csv_stream)

        if not reader.fieldnames:
            raise ValidationError("CSV file is empty or missing header columns.")

        normalized_headers = {col.strip().lower(): col for col in reader.fieldnames if col}
        missing_columns = REQUIRED_CSV_COLUMNS - set(normalized_headers.keys())
        if missing_columns:
            raise ValidationError(
                f"Missing required CSV column(s): {', '.join(sorted(missing_columns))}."
            )

        # 3. Resolve and validate target cloud account if specified
        target_cloud_account: CloudAccount | None = None
        if default_cloud_account_id:
            target_cloud_account = await self.repository.get_cloud_account_by_id(
                default_cloud_account_id, organization.id
            )
            if not target_cloud_account:
                raise NotFoundError("Specified cloud account not found for this organization.")
            if not target_cloud_account.is_active:
                raise ValidationError("Specified cloud account is currently inactive.")

        # 4. Initialize IngestionBatch record
        batch = IngestionBatch(
            organization_id=organization.id,
            cloud_account_id=target_cloud_account.id if target_cloud_account else None,
            source_type="CSV_UPLOAD",
            dedup_confidence="PROVIDER_ID_EXACT",
            restatement_mode="PRESERVE_EXISTING",
            file_name=filename,
            status="PROCESSING",
            started_at=datetime.now(timezone.utc),
        )
        await self.repository.create_ingestion_batch(batch)

        # Audit log import initiation
        await self.auth_repository.record_audit_log(
            action="CSV_IMPORT_INITIATED",
            resource_type="INGESTION_BATCH",
            resource_id=str(batch.id),
            user_id=user_id,
            organization_id=organization.id,
            ip_address=client_ip,
            user_agent=user_agent,
            details={"file_name": filename, "file_size_bytes": len(file_bytes)},
        )

        row_errors: list[IngestionRowError] = []
        valid_records: list[CostRecord] = []
        duplicate_count = 0
        total_rows = 0

        # In-memory deduplication set for this batch: (cloud_account_id, billing_date, line_identity_hash)
        seen_keys_in_batch: set[tuple[uuid.UUID, date, str]] = set()

        # Cache of FX rates and cloud accounts to minimize repetitive DB roundtrips
        fx_cache: dict[tuple[str, str, date], ExchangeRate | None] = {}
        account_cache: dict[str, CloudAccount | str | None] = {}
        if target_cloud_account:
            account_cache[str(target_cloud_account.id)] = target_cloud_account
            account_cache[target_cloud_account.account_identifier] = target_cloud_account
            account_cache[target_cloud_account.account_name] = target_cloud_account

        try:
            for row_idx, raw_row in enumerate(reader, start=2):
                total_rows += 1
                row = {k.strip().lower(): (v.strip() if v else "") for k, v in raw_row.items() if k}
                raw_snippet = json.dumps(raw_row, default=str)[:500]

                # A. Billing Date validation
                date_str = row.get("billing_date", "")
                try:
                    billing_date = datetime.strptime(date_str, "%Y-%m-%d").date()
                except (ValueError, TypeError):
                    row_errors.append(
                        IngestionRowError(
                            organization_id=organization.id,
                            ingestion_batch_id=batch.id,
                            row_number=row_idx,
                            raw_snippet=raw_snippet,
                            error_message=f"Invalid billing_date '{date_str}'; expected YYYY-MM-DD.",
                        )
                    )
                    continue

                # B. Cost Amount validation
                amount_str = row.get("original_cost_amount", "")
                try:
                    original_cost_amount = Decimal(amount_str).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                except (InvalidOperation, TypeError):
                    row_errors.append(
                        IngestionRowError(
                            organization_id=organization.id,
                            ingestion_batch_id=batch.id,
                            row_number=row_idx,
                            raw_snippet=raw_snippet,
                            error_message=f"Invalid original_cost_amount '{amount_str}'; must be numeric.",
                        )
                    )
                    continue

                # C. Currency validation
                original_currency = row.get("original_currency", "").upper()
                if len(original_currency) != 3:
                    row_errors.append(
                        IngestionRowError(
                            organization_id=organization.id,
                            ingestion_batch_id=batch.id,
                            row_number=row_idx,
                            raw_snippet=raw_snippet,
                            error_message=f"Invalid original_currency '{original_currency}'; must be 3-letter ISO code.",
                        )
                    )
                    continue

                # D. Cloud account resolution (explicit upload-level account preferred)
                cloud_account = target_cloud_account
                row_account_id = (
                    row.get("cloud_account_id", "")
                    or row.get("account_identifier", "")
                    or row.get("subscription_id", "")
                )
                row_provider = row.get("provider", "").upper() or None
                ambiguous_account = False

                if not cloud_account and row_account_id:
                    cache_key = f"{row_provider or '*'}:{row_account_id}"
                    if cache_key not in account_cache:
                        found = None
                        try:
                            acc_uuid = uuid.UUID(row_account_id)
                            candidate = await self.repository.get_cloud_account_by_id(acc_uuid, organization.id)
                            if candidate and candidate.is_active:
                                found = candidate
                        except ValueError:
                            matches = await self.repository.find_active_cloud_accounts_by_identifier(
                                row_account_id, organization.id, provider=row_provider
                            )
                            if len(matches) > 1:
                                account_cache[cache_key] = "AMBIGUOUS"
                            elif len(matches) == 1:
                                found = matches[0]
                        if account_cache.get(cache_key) != "AMBIGUOUS":
                            account_cache[cache_key] = found

                    cached_acc = account_cache.get(cache_key)
                    if cached_acc == "AMBIGUOUS":
                        ambiguous_account = True
                        cloud_account = None
                    else:
                        cloud_account = cached_acc  # type: ignore[assignment]

                if ambiguous_account:
                    row_errors.append(
                        IngestionRowError(
                            organization_id=organization.id,
                            ingestion_batch_id=batch.id,
                            row_number=row_idx,
                            raw_snippet=raw_snippet,
                            error_message=(
                                f"Ambiguous cloud account identifier '{row_account_id}' matches multiple active accounts; "
                                "specify cloud_account_id or select a target account."
                            ),
                        )
                    )
                    continue

                if not cloud_account and not row_account_id:
                    # Fallback to the organization's first active cloud account only when no row identifier was provided
                    active_accounts = await self.repository.get_active_cloud_accounts(organization.id)
                    if active_accounts:
                        cloud_account = active_accounts[0]
                        account_cache[str(cloud_account.id)] = cloud_account

                if not cloud_account:
                    row_errors.append(
                        IngestionRowError(
                            organization_id=organization.id,
                            ingestion_batch_id=batch.id,
                            row_number=row_idx,
                            raw_snippet=raw_snippet,
                            error_message="No valid active cloud account found for record.",
                        )
                    )
                    continue

                # E. Required string dimensions
                service_name = row.get("service_name", "").strip()
                if not service_name:
                    row_errors.append(
                        IngestionRowError(
                            organization_id=organization.id,
                            ingestion_batch_id=batch.id,
                            row_number=row_idx,
                            raw_snippet=raw_snippet,
                            error_message="service_name is required.",
                        )
                    )
                    continue

                resource_id = row.get("resource_id", "").strip() or "__UNSPECIFIED_RESOURCE__"
                provider_line_item_id = row.get("provider_line_item_id", "").strip() or None
                resource_name = row.get("resource_name", "").strip() or None
                region = row.get("region", "").strip() or "GLOBAL"
                sku_id = row.get("sku_id", "").strip() or None
                meter_name = row.get("meter_name", "").strip() or None
                usage_type = row.get("usage_type", "").strip() or None
                charge_type = row.get("charge_type", "").strip() or None
                pricing_unit = row.get("pricing_unit", "").strip() or None

                usage_quantity_str = row.get("usage_quantity", "0.0")
                try:
                    usage_quantity = Decimal(usage_quantity_str).quantize(Decimal("0.000001"))
                except (InvalidOperation, TypeError):
                    usage_quantity = Decimal("0.000000")

                # F. Deduplication hashes formulation matching §12.2 and §18.1
                if provider_line_item_id:
                    dedup_tier = "PROVIDER_ID_EXACT"
                    line_identity_hash = hashlib.sha256(
                        provider_line_item_id.strip().encode("utf-8")
                    ).hexdigest()
                else:
                    dedup_tier = "DIMENSION_AGGREGATED"
                    identity_key = f"{service_name}|{resource_id}|{region}|{sku_id or ''}|{usage_type or ''}|{charge_type or ''}|{original_currency}"
                    line_identity_hash = hashlib.sha256(identity_key.encode("utf-8")).hexdigest()

                content_key = f"{line_identity_hash}|{usage_quantity}|{original_cost_amount}"
                content_hash = hashlib.sha256(content_key.encode("utf-8")).hexdigest()

                dedup_key = (cloud_account.id, billing_date, line_identity_hash)

                # Check duplicate within this batch
                if dedup_key in seen_keys_in_batch:
                    duplicate_count += 1
                    continue
                seen_keys_in_batch.add(dedup_key)

                # Check duplicate against database records
                existing = await self.repository.get_existing_hashes(
                    organization.id, cloud_account.id, {billing_date}, {line_identity_hash}
                )
                if existing:
                    duplicate_count += 1
                    continue

                # G. FX Snapshot calculation matching trg_validate_cost_record_fx_snapshot
                converted_currency = organization.default_currency
                fx_key = (original_currency, converted_currency, billing_date)
                if fx_key not in fx_cache:
                    fx_rate = await self.repository.get_effective_exchange_rate(
                        organization.id, original_currency, converted_currency, billing_date
                    )
                    fx_cache[fx_key] = fx_rate
                else:
                    fx_rate = fx_cache[fx_key]

                if not fx_rate:
                    row_errors.append(
                        IngestionRowError(
                            organization_id=organization.id,
                            ingestion_batch_id=batch.id,
                            row_number=row_idx,
                            raw_snippet=raw_snippet,
                            error_message=(
                                f"No active exchange rate found for {original_currency} -> "
                                f"{converted_currency} effective on {billing_date}."
                            ),
                        )
                    )
                    continue

                # Calculate converted amount matching trigger rule: ROUND(original * rate, 4)
                exchange_rate_val = fx_rate.rate
                converted_amount = (original_cost_amount * exchange_rate_val).quantize(
                    Decimal("0.0001"), rounding=ROUND_HALF_UP
                )

                # Parse optional tags
                tags_data = None
                raw_tags = row.get("tags", "") or row.get("tags_json", "")
                if raw_tags:
                    try:
                        tags_data = json.loads(raw_tags)
                    except json.JSONDecodeError:
                        # Try parsing key=value; key2=val2
                        parsed = {}
                        for part in raw_tags.split(";"):
                            if "=" in part:
                                k, v = part.split("=", 1)
                                parsed[k.strip()] = v.strip()
                        tags_data = parsed if parsed else None

                cost_record = CostRecord(
                    organization_id=organization.id,
                    cloud_account_id=cloud_account.id,
                    ingestion_batch_id=batch.id,
                    billing_date=billing_date,
                    provider_line_item_id=provider_line_item_id,
                    service_name=service_name,
                    resource_id=resource_id,
                    resource_name=resource_name,
                    region=region,
                    sku_id=sku_id,
                    meter_name=meter_name,
                    usage_type=usage_type,
                    charge_type=charge_type,
                    pricing_unit=pricing_unit,
                    usage_quantity=usage_quantity,
                    original_cost_amount=original_cost_amount,
                    original_currency=original_currency,
                    converted_cost_amount=converted_amount,
                    converted_currency=converted_currency,
                    exchange_rate_id=fx_rate.id,
                    exchange_rate=fx_rate.rate,
                    exchange_rate_date=fx_rate.effective_date,
                    exchange_rate_source=fx_rate.source,
                    tags_json=tags_data,
                    line_identity_hash=line_identity_hash,
                    content_hash=content_hash,
                )
                valid_records.append(cost_record)

            # Persist valid records and recorded row errors
            if valid_records:
                await self.repository.bulk_insert_cost_records(valid_records)

            if row_errors:
                await self.repository.record_row_errors(row_errors)

            # Update batch statistics
            batch.total_rows = total_rows
            batch.ingested_rows = len(valid_records)
            batch.duplicate_rows = duplicate_count
            batch.unallocated_rows = len(valid_records)
            batch.status = "COMPLETED"
            batch.completed_at = datetime.now(timezone.utc)
            await self.repository.update_ingestion_batch(batch)

            # Audit log success
            await self.auth_repository.record_audit_log(
                action="CSV_IMPORT_SUCCESS",
                resource_type="INGESTION_BATCH",
                resource_id=str(batch.id),
                user_id=user_id,
                organization_id=organization.id,
                ip_address=client_ip,
                user_agent=user_agent,
                details={
                    "total_rows": total_rows,
                    "ingested_rows": len(valid_records),
                    "duplicate_rows": duplicate_count,
                    "error_rows": len(row_errors),
                },
            )

            # Return response
            error_dtos = [
                IngestionRowErrorResponse(
                    id=err.id or idx + 1,
                    row_number=err.row_number,
                    raw_snippet=err.raw_snippet,
                    error_message=err.error_message,
                    created_at=err.created_at or datetime.now(timezone.utc),
                )
                for idx, err in enumerate(row_errors)
            ]

            return CsvIngestResponse(
                batch_id=batch.id,
                status=batch.status,
                total_rows=total_rows,
                ingested_rows=len(valid_records),
                duplicate_rows=duplicate_count,
                error_rows=len(row_errors),
                message=f"Successfully processed {total_rows} rows: {len(valid_records)} ingested, {duplicate_count} duplicates skipped, {len(row_errors)} errors.",
                errors=error_dtos,
            )

        except Exception as exc:
            logger.exception("CSV ingestion failed unexpectedly: %s", exc)
            try:
                batch.status = "FAILED"
                batch.error_message = str(exc)[:500]
                batch.completed_at = datetime.now(timezone.utc)
                await self.repository.update_ingestion_batch(batch)

                await self.auth_repository.record_audit_log(
                    action="CSV_IMPORT_FAILED",
                    resource_type="INGESTION_BATCH",
                    resource_id=str(batch.id),
                    user_id=user_id,
                    organization_id=organization.id,
                    ip_address=client_ip,
                    user_agent=user_agent,
                    details={"error": str(exc)},
                )
            except Exception as update_err:
                logger.warning("Could not persist FAILED status to batch: %s", update_err)
                await self.session.rollback()
            raise

    async def delete_ingestion_batch(
        self,
        batch_id: uuid.UUID,
        organization: Organization,
        user_id: uuid.UUID,
        client_ip: str | None = None,
        user_agent: str | None = None,
    ) -> DeleteIngestionBatchResponse:
        """Remove an uploaded ingestion batch and its associated cost records/errors."""
        batch = await self.repository.get_batch_by_id(batch_id, organization.id)
        if not batch:
            raise NotFoundError("Ingestion batch not found.")

        file_name = batch.file_name
        deleted_records = await self.repository.delete_batch_and_records(
            batch_id=batch_id,
            organization_id=organization.id,
        )

        await self.auth_repository.record_audit_log(
            action="CSV_BATCH_DELETED",
            resource_type="INGESTION_BATCH",
            resource_id=str(batch_id),
            user_id=user_id,
            organization_id=organization.id,
            ip_address=client_ip,
            user_agent=user_agent,
            details={
                "file_name": file_name,
                "deleted_cost_records": deleted_records,
            },
        )

        label = file_name or str(batch_id)[:8]
        return DeleteIngestionBatchResponse(
            batch_id=batch_id,
            file_name=file_name,
            deleted_cost_records=deleted_records,
            message=f"Removed '{label}' and deleted {deleted_records} cost record(s).",
        )
