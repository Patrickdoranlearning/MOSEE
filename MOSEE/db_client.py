"""
MOSEE Database Client Module

Handles all database operations for storing and retrieving
stock analysis results using PostgreSQL (Vercel Postgres).
"""

import os
from datetime import datetime, date
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse, parse_qs
import json

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor, Json
except ImportError:
    raise ImportError(
        "psycopg2 is required. Install with: pip install psycopg2-binary"
    )

import numpy as np


def convert_numpy_types(value):
    """Convert numpy types to Python native types for database storage."""
    if value is None:
        return None
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, (np.integer, np.int64, np.int32)):
        return int(value)
    if isinstance(value, (np.floating, np.float64, np.float32)):
        if np.isnan(value) or np.isinf(value):
            return None
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    # Handle Python float NaN
    if isinstance(value, float) and (value != value or value == float('inf') or value == float('-inf')):
        return None
    return value


def clean_dict_for_json(d):
    """Recursively clean a dict/list, converting NaN/Inf/numpy types to JSON-safe values."""
    if isinstance(d, dict):
        return {k: clean_dict_for_json(v) for k, v in d.items()}
    if isinstance(d, list):
        return [clean_dict_for_json(item) for item in d]
    return convert_numpy_types(d)


def get_connection():
    """
    Create a database connection using environment variables.
    
    Supports Neon/Vercel Postgres connection strings.
    """
    # Try Vercel's combined URL first
    database_url = os.environ.get("POSTGRES_URL") or os.environ.get("DATABASE_URL")
    
    if database_url:
        # Parse the URL to extract components
        # Neon URLs look like: postgres://user:pass@host/dbname?sslmode=require
        parsed = urlparse(database_url)
        
        # Extract connection parameters
        dbname = parsed.path[1:] if parsed.path else None  # Remove leading /
        user = parsed.username
        password = parsed.password
        host = parsed.hostname
        port = parsed.port or 5432
        
        # Parse query parameters for sslmode
        query_params = parse_qs(parsed.query)
        sslmode = query_params.get('sslmode', ['require'])[0]
        
        return psycopg2.connect(
            dbname=dbname,
            user=user,
            password=password,
            host=host,
            port=port,
            sslmode=sslmode,
            cursor_factory=RealDictCursor
        )
    
    # Fall back to individual variables
    return psycopg2.connect(
        host=os.environ.get("POSTGRES_HOST"),
        database=os.environ.get("POSTGRES_DATABASE"),
        user=os.environ.get("POSTGRES_USER"),
        password=os.environ.get("POSTGRES_PASSWORD"),
        port=os.environ.get("POSTGRES_PORT", "5432"),
        sslmode="require",
        cursor_factory=RealDictCursor
    )


def init_database():
    """
    Initialize database tables if they don't exist.
    Call this once when setting up the database.
    """
    conn = get_connection()
    cur = conn.cursor()
    
    # Create analysis runs table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mosee_analysis_runs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            run_date TIMESTAMPTZ NOT NULL DEFAULT now(),
            stocks_analyzed INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'completed', 'failed')),
            error_message TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)

    # Additive columns for progress tracking + trigger metadata.
    # Wrapped so an older deployment migrates forward without losing data.
    for col, ddl in [
        ("kind", "ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS kind TEXT NOT NULL DEFAULT 'scheduled'"),
        ("triggered_by", "ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS triggered_by TEXT"),
        ("total_stocks", "ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS total_stocks INTEGER NOT NULL DEFAULT 0"),
        ("current_index", "ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS current_index INTEGER NOT NULL DEFAULT 0"),
        ("current_ticker", "ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS current_ticker TEXT"),
        ("started_at", "ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS started_at TIMESTAMPTZ"),
        ("finished_at", "ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS finished_at TIMESTAMPTZ"),
        ("scope", "ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS scope JSONB DEFAULT '{}'::jsonb"),
    ]:
        cur.execute(ddl)

    # Widen the status CHECK to include 'pending' (API row created before the
    # workflow boots). Drop-and-recreate is the simplest portable form.
    cur.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conrelid = 'mosee_analysis_runs'::regclass
                  AND conname = 'mosee_analysis_runs_status_check'
            ) THEN
                ALTER TABLE mosee_analysis_runs DROP CONSTRAINT mosee_analysis_runs_status_check;
            END IF;
        END $$;
    """)
    cur.execute("""
        ALTER TABLE mosee_analysis_runs
        ADD CONSTRAINT mosee_analysis_runs_status_check
        CHECK (status IN ('pending', 'running', 'completed', 'failed'))
    """)
    
    # Create stock analyses table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mosee_stock_analyses (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            run_id UUID REFERENCES mosee_analysis_runs(id) ON DELETE CASCADE,
            ticker TEXT NOT NULL,
            company_name TEXT,
            industry TEXT,
            country TEXT,
            cap_size TEXT,
            analysis_date DATE NOT NULL DEFAULT CURRENT_DATE,
            current_price NUMERIC,
            market_cap NUMERIC,
            verdict TEXT NOT NULL CHECK (verdict IN (
                'STRONG BUY', 'BUY', 'ACCUMULATE', 'HOLD', 
                'WATCHLIST', 'REDUCE', 'SELL', 'AVOID', 'INSUFFICIENT DATA'
            )),
            quality_grade TEXT CHECK (quality_grade IN ('A+', 'A', 'B', 'C', 'D', 'F')),
            quality_score NUMERIC,
            margin_of_safety NUMERIC,
            has_margin_of_safety BOOLEAN DEFAULT false,
            buy_below_price NUMERIC,
            valuation_conservative NUMERIC,
            valuation_base NUMERIC,
            valuation_optimistic NUMERIC,
            valuation_confidence TEXT,
            perspectives JSONB DEFAULT '[]'::jsonb,
            strengths JSONB DEFAULT '[]'::jsonb,
            concerns JSONB DEFAULT '[]'::jsonb,
            action_items JSONB DEFAULT '[]'::jsonb,
            all_metrics JSONB DEFAULT '{}'::jsonb,
            pad_mos NUMERIC,
            dcf_mos NUMERIC,
            book_mos NUMERIC,
            pad_mosee NUMERIC,
            dcf_mosee NUMERIC,
            book_mosee NUMERIC,
            confidence_level TEXT,
            confidence_score NUMERIC,
            implied_annual_return NUMERIC,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE(ticker, analysis_date)
        )
    """)

    # Additive columns for mosee_stock_analyses. The prod table already exists,
    # so a CREATE-only path won't migrate it — follow the same ADD COLUMN IF NOT
    # EXISTS loop the runs table uses above.
    for col, ddl in [
        ("implied_annual_return", "ALTER TABLE mosee_stock_analyses ADD COLUMN IF NOT EXISTS implied_annual_return NUMERIC"),
    ]:
        cur.execute(ddl)
    
    # Create indexes
    cur.execute("CREATE INDEX IF NOT EXISTS idx_mosee_analyses_ticker ON mosee_stock_analyses(ticker)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_mosee_analyses_date ON mosee_stock_analyses(analysis_date DESC)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_mosee_analyses_verdict ON mosee_stock_analyses(verdict)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_mosee_analyses_quality ON mosee_stock_analyses(quality_grade)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_mosee_analyses_run_id ON mosee_stock_analyses(run_id)")

    # Create raw data table for data transparency/auditing
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mosee_raw_data (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker TEXT NOT NULL,
            analysis_date DATE NOT NULL DEFAULT CURRENT_DATE,
            balance_sheet JSONB DEFAULT '{}'::jsonb,
            income_statement JSONB DEFAULT '{}'::jsonb,
            cash_flow JSONB DEFAULT '{}'::jsonb,
            market_data JSONB DEFAULT '{}'::jsonb,
            currency_info JSONB DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE(ticker, analysis_date)
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_mosee_raw_data_ticker ON mosee_raw_data(ticker)")

    # Financial data warehouse — accumulates history over time
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mosee_financial_history (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker TEXT NOT NULL,
            statement_type TEXT NOT NULL CHECK (statement_type IN (
                'income_statement', 'balance_sheet', 'cash_flow'
            )),
            fiscal_year INTEGER NOT NULL,
            data JSONB NOT NULL DEFAULT '{}'::jsonb,
            currency TEXT NOT NULL DEFAULT 'USD',
            source TEXT NOT NULL DEFAULT 'yfinance',
            fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE(ticker, statement_type, fiscal_year)
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_fh_ticker_stmt ON mosee_financial_history(ticker, statement_type)")

    # ─── Prospective validation ledger (verdict outcomes) ────────────────────
    # Every enrolled verdict becomes a triple-barrier bet (profit-take / stop /
    # expiry) labeled by first touch on EUR total return. Additive only — this
    # table joins mosee_financial_history in the "never DELETE" sacred-history
    # set (SET NULL FKs, so clear_all_data() cannot vaporize outcome rows).
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mosee_verdict_outcomes (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

            -- Identity + provenance. SET NULL (never CASCADE): outcomes must
            -- survive clear_all_data() and any analysis-row deletion.
            ticker TEXT NOT NULL,
            entry_analysis_date DATE NOT NULL,
            analysis_id UUID REFERENCES mosee_stock_analyses(id) ON DELETE SET NULL,
            run_id UUID REFERENCES mosee_analysis_runs(id) ON DELETE SET NULL,

            -- The signal being tested. INSUFFICIENT DATA is deliberately absent
            -- from the CHECK: it is not a signal and is never enrolled.
            verdict TEXT NOT NULL CHECK (verdict IN (
                'STRONG BUY', 'BUY', 'ACCUMULATE', 'HOLD',
                'WATCHLIST', 'REDUCE', 'SELL', 'AVOID'
            )),

            -- Covariate snapshot: self-sufficient even if the analysis row is deleted.
            quality_grade TEXT,
            quality_score NUMERIC,
            margin_of_safety NUMERIC,
            confidence_score NUMERIC,

            -- Entry pricing, fully auditable. Native close is the snapshot close
            -- in trading-currency MAJOR units (GBp already normalized upstream).
            -- fx_native_to_eur is the composed cross rate at entry
            -- (= trading_to_usd_rate / eur_to_usd_rate). NULL = FX unavailable —
            -- NEVER a fabricated 1.0. entry_price_eur = native × fx (NULL if fx NULL).
            entry_price_native NUMERIC,
            entry_currency TEXT,
            fx_native_to_eur NUMERIC,
            entry_price_eur NUMERIC,
            entry_price_usd NUMERIC,
            entry_price_source TEXT NOT NULL DEFAULT 'analysis_close',

            -- Triple-barrier configuration (per-row, so policy changes never
            -- rewrite history). Returns are FRACTIONS: 1.00 = +100%, -0.50 = -50%.
            barrier_up NUMERIC NOT NULL DEFAULT 1.00 CHECK (barrier_up > 0),
            barrier_down NUMERIC NOT NULL DEFAULT -0.50 CHECK (barrier_down > -1 AND barrier_down < 0),
            horizon_days INTEGER NOT NULL DEFAULT 1826 CHECK (horizon_days > 0),
            expiry_date DATE NOT NULL,
            benchmark_ticker TEXT NOT NULL DEFAULT 'ACWI',

            -- Lifecycle. OPEN is the only non-terminal state; first touch wins.
            status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN (
                'OPEN', 'PT_HIT', 'STOP_HIT', 'EXPIRED', 'DELISTED', 'ACQUIRED'
            )),
            label_date DATE,
            time_to_barrier_days INTEGER,
            terminal_return NUMERIC,
            max_drawdown NUMERIC,
            benchmark_return NUMERIC,

            -- Marking bookkeeping (OPEN rows). A blocked mark records WHY — a row
            -- is never silently stale and never fabricated.
            last_marked_at TIMESTAMPTZ,
            last_mark_date DATE,
            last_return NUMERIC,
            mark_source TEXT,
            mark_blocked_reason TEXT,
            consecutive_blocked_marks INTEGER NOT NULL DEFAULT 0,

            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),

            -- One enrollment per ticker per analysis day → set-based idempotence.
            UNIQUE(ticker, entry_analysis_date),

            -- Terminal states must carry their evidence.
            CHECK (status = 'OPEN' OR label_date IS NOT NULL)
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_mvo_status  ON mosee_verdict_outcomes(status)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_mvo_ticker  ON mosee_verdict_outcomes(ticker)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_mvo_verdict ON mosee_verdict_outcomes(verdict)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_mvo_open_expiry ON mosee_verdict_outcomes(expiry_date) WHERE status = 'OPEN'")

    # Create SEC filings cache table (for AI analysis)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mosee_sec_filings (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) NOT NULL,
            filing_year INTEGER NOT NULL,
            filing_type VARCHAR(10) DEFAULT '10-K',
            sections JSONB DEFAULT '{}'::jsonb,
            fetched_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(ticker, filing_year, filing_type)
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_sec_filings_ticker ON mosee_sec_filings(ticker)")

    # Create AI analysis results table (separate from quantitative analyses)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mosee_ai_analyses (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) NOT NULL,
            analysis_date DATE NOT NULL DEFAULT CURRENT_DATE,
            filing_years JSONB DEFAULT '[]'::jsonb,
            dimensions JSONB DEFAULT '[]'::jsonb,
            executive_summary TEXT,
            key_findings JSONB DEFAULT '[]'::jsonb,
            red_flags JSONB DEFAULT '[]'::jsonb,
            competitive_advantages JSONB DEFAULT '[]'::jsonb,
            management_assessment TEXT,
            composite_ai_score NUMERIC(5,2),
            model_used VARCHAR(50),
            created_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(ticker, analysis_date)
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_ai_analyses_ticker ON mosee_ai_analyses(ticker)")

    # ─── Wealth Tree Auth Tables ─────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mosee_users (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            email TEXT UNIQUE NOT NULL,
            name TEXT,
            password_hash TEXT,
            email_verified TIMESTAMPTZ,
            image TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_mosee_users_email ON mosee_users(email)")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS mosee_accounts (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES mosee_users(id) ON DELETE CASCADE,
            type TEXT NOT NULL,
            provider TEXT NOT NULL,
            provider_account_id TEXT NOT NULL,
            refresh_token TEXT,
            access_token TEXT,
            expires_at INTEGER,
            token_type TEXT,
            scope TEXT,
            id_token TEXT,
            UNIQUE(provider, provider_account_id)
        )
    """)

    # ─── Wealth Tree Data Tables ─────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS wt_profiles (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID UNIQUE NOT NULL REFERENCES mosee_users(id) ON DELETE CASCADE,
            currency TEXT NOT NULL DEFAULT 'USD',
            annual_income NUMERIC,
            savings_rate_target NUMERIC DEFAULT 0.10,
            emergency_fund_target_months INTEGER DEFAULT 6,
            retirement_age_target INTEGER DEFAULT 65,
            current_age INTEGER,
            risk_tolerance TEXT DEFAULT 'moderate'
                CHECK (risk_tolerance IN ('conservative', 'moderate', 'aggressive')),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS wt_income (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES mosee_users(id) ON DELETE CASCADE,
            entry_date DATE NOT NULL,
            source TEXT NOT NULL DEFAULT 'salary',
            amount NUMERIC NOT NULL,
            is_recurring BOOLEAN DEFAULT true,
            recurrence_frequency TEXT DEFAULT NULL
                CHECK (recurrence_frequency IN ('weekly', 'biweekly', 'monthly')),
            recurring_parent_id UUID REFERENCES wt_income(id) ON DELETE CASCADE,
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_wt_income_user_date ON wt_income(user_id, entry_date DESC)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_wt_income_recurring ON wt_income(user_id) WHERE recurrence_frequency IS NOT NULL AND recurring_parent_id IS NULL")

    # Migration: add recurring columns if tables already exist
    cur.execute("""
        DO $$ BEGIN
            ALTER TABLE wt_income ADD COLUMN IF NOT EXISTS recurrence_frequency TEXT DEFAULT NULL;
            ALTER TABLE wt_income ADD COLUMN IF NOT EXISTS recurring_parent_id UUID REFERENCES wt_income(id) ON DELETE CASCADE;
        EXCEPTION WHEN others THEN NULL;
        END $$;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS wt_expenses (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES mosee_users(id) ON DELETE CASCADE,
            entry_date DATE NOT NULL,
            category TEXT NOT NULL,
            amount NUMERIC NOT NULL,
            is_recurring BOOLEAN DEFAULT false,
            recurrence_frequency TEXT DEFAULT NULL
                CHECK (recurrence_frequency IN ('weekly', 'biweekly', 'monthly')),
            recurring_parent_id UUID REFERENCES wt_expenses(id) ON DELETE CASCADE,
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_wt_expenses_user_date ON wt_expenses(user_id, entry_date DESC)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_wt_expenses_recurring ON wt_expenses(user_id) WHERE recurrence_frequency IS NOT NULL AND recurring_parent_id IS NULL")

    # Migration: add recurring columns if tables already exist
    cur.execute("""
        DO $$ BEGIN
            ALTER TABLE wt_expenses ADD COLUMN IF NOT EXISTS recurrence_frequency TEXT DEFAULT NULL;
            ALTER TABLE wt_expenses ADD COLUMN IF NOT EXISTS recurring_parent_id UUID REFERENCES wt_expenses(id) ON DELETE CASCADE;
        EXCEPTION WHEN others THEN NULL;
        END $$;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS wt_savings (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES mosee_users(id) ON DELETE CASCADE,
            entry_date DATE NOT NULL,
            amount NUMERIC NOT NULL,
            account_type TEXT DEFAULT 'general',
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE(user_id, entry_date, account_type)
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_wt_savings_user_date ON wt_savings(user_id, entry_date DESC)")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS wt_investments (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES mosee_users(id) ON DELETE CASCADE,
            asset_type TEXT NOT NULL,
            name TEXT NOT NULL,
            ticker TEXT,
            purchase_date DATE,
            purchase_price NUMERIC,
            quantity NUMERIC,
            current_value NUMERIC,
            account TEXT DEFAULT 'taxable',
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_wt_investments_user ON wt_investments(user_id)")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS wt_net_worth (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES mosee_users(id) ON DELETE CASCADE,
            snapshot_date DATE NOT NULL,
            total_assets NUMERIC NOT NULL DEFAULT 0,
            total_liabilities NUMERIC NOT NULL DEFAULT 0,
            net_worth NUMERIC NOT NULL DEFAULT 0,
            breakdown JSONB DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE(user_id, snapshot_date)
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_wt_net_worth_user_date ON wt_net_worth(user_id, snapshot_date DESC)")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS wt_goals (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES mosee_users(id) ON DELETE CASCADE,
            cure_number INTEGER NOT NULL CHECK (cure_number BETWEEN 1 AND 7),
            title TEXT NOT NULL,
            description TEXT,
            target_amount NUMERIC,
            current_amount NUMERIC DEFAULT 0,
            target_date DATE,
            status TEXT DEFAULT 'active' CHECK (status IN ('active', 'completed', 'paused')),
            tree_tier TEXT NOT NULL CHECK (tree_tier IN ('roots', 'trunk', 'branches', 'canopy', 'fruits')),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_wt_goals_user ON wt_goals(user_id)")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS wt_debts (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES mosee_users(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            debt_type TEXT NOT NULL,
            original_amount NUMERIC,
            current_balance NUMERIC NOT NULL,
            interest_rate NUMERIC,
            minimum_payment NUMERIC,
            monthly_payment NUMERIC,
            payoff_date DATE,
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_wt_debts_user ON wt_debts(user_id)")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS wt_skills (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES mosee_users(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            category TEXT,
            cost NUMERIC DEFAULT 0,
            expected_income_increase NUMERIC,
            start_date DATE,
            completion_date DATE,
            status TEXT DEFAULT 'planned' CHECK (status IN ('planned', 'in_progress', 'completed')),
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_wt_skills_user ON wt_skills(user_id)")

    conn.commit()
    cur.close()
    conn.close()

    print("Database tables initialized successfully!")


class MOSEEDatabaseClient:
    """
    Client for MOSEE database operations.
    """
    
    def __init__(self):
        """Initialize the client."""
        self.conn = None
    
    def _get_conn(self):
        """Get or create a connection."""
        if self.conn is None or self.conn.closed:
            self.conn = get_connection()
        return self.conn
    
    def close(self):
        """Close the connection."""
        if self.conn and not self.conn.closed:
            self.conn.close()
    
    def start_analysis_run(
        self,
        run_id: Optional[str] = None,
        kind: str = "scheduled",
        triggered_by: Optional[str] = None,
        scope: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Create a new analysis run record, or claim an existing pre-created one
        (the API route inserts a 'pending' row before dispatching the workflow,
        and the script claims it when it boots so the UI shows continuity).
        """
        conn = self._get_conn()
        cur = conn.cursor()

        scope_json = json.dumps(scope or {})

        if run_id:
            # Claim a pre-created run row — flip it to 'running' and stamp started_at.
            cur.execute(
                """
                UPDATE mosee_analysis_runs
                SET status = 'running',
                    started_at = COALESCE(started_at, now()),
                    kind = COALESCE(NULLIF(%s, ''), kind),
                    triggered_by = COALESCE(triggered_by, %s),
                    scope = COALESCE(scope, '{}'::jsonb) || %s::jsonb
                WHERE id = %s
                RETURNING id
                """,
                (kind, triggered_by, scope_json, run_id),
            )
            row = cur.fetchone()
            if not row:
                # Row did not exist — fall through and create one with the given id.
                cur.execute(
                    """
                    INSERT INTO mosee_analysis_runs
                        (id, status, stocks_analyzed, kind, triggered_by, started_at, scope)
                    VALUES (%s, 'running', 0, %s, %s, now(), %s::jsonb)
                    RETURNING id
                    """,
                    (run_id, kind, triggered_by, scope_json),
                )
                row = cur.fetchone()
        else:
            cur.execute(
                """
                INSERT INTO mosee_analysis_runs
                    (status, stocks_analyzed, kind, triggered_by, started_at, scope)
                VALUES ('running', 0, %s, %s, now(), %s::jsonb)
                RETURNING id
                """,
                (kind, triggered_by, scope_json),
            )
            row = cur.fetchone()

        conn.commit()
        cur.close()
        return str(row['id'])

    def update_run_progress(
        self,
        run_id: str,
        current_index: int,
        total_stocks: int,
        current_ticker: Optional[str] = None,
    ):
        """Write incremental progress so the UI can show '423/7049 ✦ AAPL'."""
        try:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE mosee_analysis_runs
                SET current_index = %s,
                    total_stocks = GREATEST(total_stocks, %s),
                    current_ticker = %s
                WHERE id = %s
                """,
                (current_index, total_stocks, current_ticker, run_id),
            )
            conn.commit()
            cur.close()
        except Exception as e:
            # Progress writes must never crash the analysis loop.
            print(f"  [warn] progress update failed: {e}")

    def update_run_scope(self, run_id: str, scope_patch: Dict[str, Any]):
        """
        Shallow-merge additional keys into a run's scope JSONB (same `||` merge
        semantics start_analysis_run uses). Used to fold in the universe snapshot
        once the post-filter row count is known. Never crashes the run loop.
        """
        try:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE mosee_analysis_runs
                SET scope = COALESCE(scope, '{}'::jsonb) || %s::jsonb
                WHERE id = %s
                """,
                (json.dumps(clean_dict_for_json(scope_patch)), run_id),
            )
            conn.commit()
            cur.close()
        except Exception as e:
            print(f"  [warn] scope update failed: {e}")

    def complete_analysis_run(
        self,
        run_id: str,
        stocks_analyzed: int,
        error_message: Optional[str] = None
    ):
        """Mark an analysis run as completed or failed."""
        conn = self._get_conn()
        cur = conn.cursor()

        status = "failed" if error_message else "completed"

        cur.execute("""
            UPDATE mosee_analysis_runs
            SET status = %s,
                stocks_analyzed = %s,
                error_message = %s,
                finished_at = now()
            WHERE id = %s
        """, (status, stocks_analyzed, error_message, run_id))

        conn.commit()
        cur.close()
    
    def save_analysis_result(self, run_id: str, result: Dict[str, Any]) -> bool:
        """
        Save a single stock analysis result.
        """
        try:
            conn = self._get_conn()
            cur = conn.cursor()
            
            # Extract intelligence data
            intel = result.get("intelligence_report", {})
            
            # Handle nested structures
            if "quality" in intel:
                quality_grade = intel.get("quality", {}).get("grade")
                quality_score = intel.get("quality", {}).get("score")
            else:
                quality_grade = intel.get("quality_grade")
                quality_score = intel.get("quality_score")
            
            if "margin_of_safety" in intel and isinstance(intel["margin_of_safety"], dict):
                margin_of_safety = intel.get("margin_of_safety", {}).get("ratio")
                has_margin_of_safety = intel.get("margin_of_safety", {}).get("has_mos", False)
                buy_below_price = intel.get("margin_of_safety", {}).get("buy_below")
            else:
                margin_of_safety = intel.get("margin_of_safety")
                has_margin_of_safety = intel.get("has_margin_of_safety", False)
                buy_below_price = intel.get("buy_below_price")
            
            # Get valuation range
            valuation = intel.get("valuation", {})
            if isinstance(valuation, dict):
                composite = valuation.get("composite_range", {})
                valuation_conservative = composite.get("conservative")
                valuation_base = composite.get("base")
                valuation_optimistic = composite.get("optimistic")
                valuation_confidence = valuation.get("confidence")
            else:
                valuation_conservative = None
                valuation_base = None
                valuation_optimistic = None
                valuation_confidence = None
            
            # Upsert the record
            cur.execute("""
                INSERT INTO mosee_stock_analyses (
                    run_id, ticker, company_name, industry, country, cap_size,
                    analysis_date, current_price, market_cap, verdict,
                    quality_grade, quality_score, margin_of_safety, has_margin_of_safety,
                    buy_below_price, valuation_conservative, valuation_base, valuation_optimistic,
                    valuation_confidence, perspectives, strengths, concerns, action_items,
                    all_metrics, pad_mos, dcf_mos, book_mos, pad_mosee, dcf_mosee, book_mosee,
                    confidence_level, confidence_score, implied_annual_return
                ) VALUES (
                    %s, %s, %s, %s, %s, %s,
                    CURRENT_DATE, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s
                )
                ON CONFLICT (ticker, analysis_date) DO UPDATE SET
                    run_id = EXCLUDED.run_id,
                    company_name = EXCLUDED.company_name,
                    industry = EXCLUDED.industry,
                    country = EXCLUDED.country,
                    cap_size = EXCLUDED.cap_size,
                    current_price = EXCLUDED.current_price,
                    market_cap = EXCLUDED.market_cap,
                    verdict = EXCLUDED.verdict,
                    quality_grade = EXCLUDED.quality_grade,
                    quality_score = EXCLUDED.quality_score,
                    margin_of_safety = EXCLUDED.margin_of_safety,
                    has_margin_of_safety = EXCLUDED.has_margin_of_safety,
                    buy_below_price = EXCLUDED.buy_below_price,
                    valuation_conservative = EXCLUDED.valuation_conservative,
                    valuation_base = EXCLUDED.valuation_base,
                    valuation_optimistic = EXCLUDED.valuation_optimistic,
                    valuation_confidence = EXCLUDED.valuation_confidence,
                    perspectives = EXCLUDED.perspectives,
                    strengths = EXCLUDED.strengths,
                    concerns = EXCLUDED.concerns,
                    action_items = EXCLUDED.action_items,
                    all_metrics = EXCLUDED.all_metrics,
                    pad_mos = EXCLUDED.pad_mos,
                    dcf_mos = EXCLUDED.dcf_mos,
                    book_mos = EXCLUDED.book_mos,
                    pad_mosee = EXCLUDED.pad_mosee,
                    dcf_mosee = EXCLUDED.dcf_mosee,
                    book_mosee = EXCLUDED.book_mosee,
                    confidence_level = EXCLUDED.confidence_level,
                    confidence_score = EXCLUDED.confidence_score,
                    implied_annual_return = EXCLUDED.implied_annual_return,
                    updated_at = now()
            """, (
                run_id,
                result.get("Ticker Symbol", result.get("ticker")),
                result.get("company_name"),
                result.get("industry"),
                result.get("country"),
                result.get("cap_size"),
                convert_numpy_types(result.get("Current Price")),
                convert_numpy_types(result.get("Market Cap")),
                intel.get("verdict", "INSUFFICIENT DATA"),
                quality_grade,
                convert_numpy_types(quality_score),
                convert_numpy_types(margin_of_safety),
                convert_numpy_types(has_margin_of_safety),
                convert_numpy_types(buy_below_price),
                convert_numpy_types(valuation_conservative),
                convert_numpy_types(valuation_base),
                convert_numpy_types(valuation_optimistic),
                valuation_confidence,
                Json(clean_dict_for_json(intel.get("perspectives", []))),
                Json(clean_dict_for_json(intel.get("strengths", []))),
                Json(clean_dict_for_json(intel.get("concerns", []))),
                Json(clean_dict_for_json(intel.get("action_items", []))),
                Json(clean_dict_for_json(result.get("all_metrics", {}))),
                convert_numpy_types(result.get("PAD MoS")),
                convert_numpy_types(result.get("DCF MoS")),
                convert_numpy_types(result.get("Book MoS")),
                convert_numpy_types(result.get("PAD MOSEE")),
                convert_numpy_types(result.get("DCF MOSEE")),
                convert_numpy_types(result.get("Book MOSEE")),
                result.get("confidence", {}).get("level"),
                convert_numpy_types(result.get("confidence", {}).get("score")),
                convert_numpy_types(result.get("implied_annual_return")),
            ))
            
            conn.commit()
            cur.close()
            return True
            
        except Exception as e:
            print(f"Error saving analysis for {result.get('Ticker Symbol', 'unknown')}: {e}")
            # Rollback the transaction to reset connection state
            try:
                conn = self._get_conn()
                conn.rollback()
            except:
                pass
            return False
    
    def save_raw_data(self, ticker: str, raw_data: Dict[str, Any]) -> bool:
        """
        Save raw yfinance data for a ticker (for data transparency/auditing).

        Args:
            ticker: Stock ticker symbol
            raw_data: Dictionary with keys: balance_sheet, income_statement,
                      cash_flow, market_data, currency_info
        """
        try:
            conn = self._get_conn()
            cur = conn.cursor()

            cur.execute("""
                INSERT INTO mosee_raw_data (
                    ticker, analysis_date,
                    balance_sheet, income_statement, cash_flow,
                    market_data, currency_info
                ) VALUES (
                    %s, CURRENT_DATE,
                    %s, %s, %s,
                    %s, %s
                )
                ON CONFLICT (ticker, analysis_date) DO UPDATE SET
                    balance_sheet = EXCLUDED.balance_sheet,
                    income_statement = EXCLUDED.income_statement,
                    cash_flow = EXCLUDED.cash_flow,
                    market_data = EXCLUDED.market_data,
                    currency_info = EXCLUDED.currency_info
            """, (
                ticker,
                Json(clean_dict_for_json(raw_data.get('balance_sheet', {}))),
                Json(clean_dict_for_json(raw_data.get('income_statement', {}))),
                Json(clean_dict_for_json(raw_data.get('cash_flow', {}))),
                Json(clean_dict_for_json(raw_data.get('market_data', {}))),
                Json(clean_dict_for_json(raw_data.get('currency_info', {}))),
            ))

            conn.commit()
            cur.close()
            return True

        except Exception as e:
            print(f"Error saving raw data for {ticker}: {e}")
            try:
                conn = self._get_conn()
                conn.rollback()
            except:
                pass
            return False

    # ===== Financial History Warehouse Methods =====

    def save_financial_history(
        self,
        ticker: str,
        statement_type: str,
        statement_json: Dict[str, Any],
        currency: str = 'USD',
        source: str = 'yfinance',
    ) -> int:
        """
        Decompose a financial statement into per-year rows and save to warehouse.

        Append-only: historical years use ON CONFLICT DO NOTHING.
        The most recent fiscal year may be updated (data revisions).

        Args:
            ticker: Stock ticker
            statement_type: 'income_statement', 'balance_sheet', or 'cash_flow'
            statement_json: Output of dataframe_to_json() with 'line_items' and 'years'
            currency: Original reporting currency
            source: Data source identifier

        Returns:
            Number of new rows inserted
        """
        line_items = statement_json.get('line_items', {})
        years = statement_json.get('years', [])

        if not line_items or not years:
            return 0

        conn = self._get_conn()
        cur = conn.cursor()
        inserted = 0

        latest_year = max(int(y) for y in years)

        try:
            for year_str in years:
                year_int = int(year_str)

                # Build single-year data dict
                year_data = {}
                for field_name, year_values in line_items.items():
                    val = year_values.get(year_str)
                    if val is not None:
                        year_data[field_name] = val

                if not year_data:
                    continue

                if year_int == latest_year:
                    # Latest year: may be updated (restated quarterly data)
                    cur.execute("""
                        INSERT INTO mosee_financial_history
                            (ticker, statement_type, fiscal_year, data, currency, source)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (ticker, statement_type, fiscal_year) DO UPDATE SET
                            data = EXCLUDED.data,
                            source = EXCLUDED.source,
                            fetched_at = now()
                        WHERE mosee_financial_history.fetched_at < now() - INTERVAL '1 day'
                    """, (ticker, statement_type, year_int,
                          Json(clean_dict_for_json(year_data)), currency, source))
                else:
                    # Historical year: never overwrite
                    cur.execute("""
                        INSERT INTO mosee_financial_history
                            (ticker, statement_type, fiscal_year, data, currency, source)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (ticker, statement_type, fiscal_year) DO NOTHING
                    """, (ticker, statement_type, year_int,
                          Json(clean_dict_for_json(year_data)), currency, source))

                if cur.rowcount > 0:
                    inserted += 1

            conn.commit()
            cur.close()
            return inserted

        except Exception as e:
            print(f"Error saving financial history for {ticker}/{statement_type}: {e}")
            try:
                conn.rollback()
            except Exception:
                pass
            return 0

    def get_financial_history(
        self,
        ticker: str,
        statement_type: str,
    ) -> Optional[Dict[str, Any]]:
        """
        Retrieve accumulated financial history in dataframe_to_json() format.

        Returns:
            {"line_items": {"Net Income": {"2015": val, ...}}, "years": [...]}
            or None if no data.
        """
        try:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT fiscal_year, data, currency, source
                FROM mosee_financial_history
                WHERE ticker = %s AND statement_type = %s
                ORDER BY fiscal_year ASC
            """, (ticker, statement_type))
            rows = cur.fetchall()
            cur.close()

            if not rows:
                return None

            all_years = []
            line_items = {}

            for row in rows:
                year_str = str(row['fiscal_year'])
                all_years.append(year_str)
                year_data = row['data'] if isinstance(row['data'], dict) else {}

                for field_name, value in year_data.items():
                    if field_name not in line_items:
                        line_items[field_name] = {}
                    line_items[field_name][year_str] = value

            return {
                "line_items": line_items,
                "years": sorted(all_years),
            }

        except Exception as e:
            print(f"Error fetching financial history for {ticker}/{statement_type}: {e}")
            return None

    def get_financial_history_years(self, ticker: str, statement_type: str) -> List[int]:
        """Return list of fiscal years stored for this ticker/statement."""
        try:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT fiscal_year FROM mosee_financial_history
                WHERE ticker = %s AND statement_type = %s
                ORDER BY fiscal_year ASC
            """, (ticker, statement_type))
            rows = cur.fetchall()
            cur.close()
            return [row['fiscal_year'] for row in rows]
        except Exception as e:
            print(f"Error fetching history years for {ticker}: {e}")
            return []

    # ===== SEC Filing Cache Methods =====

    def save_filing(
        self,
        ticker: str,
        filing_year: int,
        filing_type: str,
        sections: Dict[str, Any],
    ) -> bool:
        """Cache a downloaded SEC filing."""
        try:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO mosee_sec_filings (ticker, filing_year, filing_type, sections)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (ticker, filing_year, filing_type) DO UPDATE SET
                    sections = EXCLUDED.sections,
                    fetched_at = NOW()
            """, (ticker, filing_year, filing_type, Json(clean_dict_for_json(sections))))
            conn.commit()
            cur.close()
            return True
        except Exception as e:
            print(f"Error caching filing for {ticker} {filing_year}: {e}")
            try:
                self._get_conn().rollback()
            except:
                pass
            return False

    def fetch_cached_filings(
        self, ticker: str, years: int = 3
    ) -> Optional[List[Dict[str, Any]]]:
        """
        Fetch cached SEC filings for a ticker.
        Returns None if no fresh cache exists (< 90 days old).
        """
        try:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT ticker, filing_year, filing_type, sections,
                       fetched_at
                FROM mosee_sec_filings
                WHERE ticker = %s
                  AND fetched_at > NOW() - INTERVAL '90 days'
                ORDER BY filing_year DESC
                LIMIT %s
            """, (ticker, years))
            rows = cur.fetchall()
            cur.close()
            return [dict(r) for r in rows] if rows else None
        except Exception as e:
            print(f"Error fetching cached filings for {ticker}: {e}")
            return None

    # ===== AI Analysis Methods =====

    def save_ai_analysis(self, result: Dict[str, Any]) -> bool:
        """Save an AI analysis result."""
        try:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO mosee_ai_analyses (
                    ticker, analysis_date, filing_years, dimensions,
                    executive_summary, key_findings, red_flags,
                    competitive_advantages, management_assessment,
                    composite_ai_score, model_used
                ) VALUES (
                    %s, CURRENT_DATE, %s, %s,
                    %s, %s, %s,
                    %s, %s,
                    %s, %s
                )
                ON CONFLICT (ticker, analysis_date) DO UPDATE SET
                    filing_years = EXCLUDED.filing_years,
                    dimensions = EXCLUDED.dimensions,
                    executive_summary = EXCLUDED.executive_summary,
                    key_findings = EXCLUDED.key_findings,
                    red_flags = EXCLUDED.red_flags,
                    competitive_advantages = EXCLUDED.competitive_advantages,
                    management_assessment = EXCLUDED.management_assessment,
                    composite_ai_score = EXCLUDED.composite_ai_score,
                    model_used = EXCLUDED.model_used
            """, (
                result.get('ticker'),
                Json(result.get('filing_years', [])),
                Json(clean_dict_for_json(result.get('dimensions', []))),
                result.get('executive_summary'),
                Json(result.get('key_findings', [])),
                Json(result.get('red_flags', [])),
                Json(result.get('competitive_advantages', [])),
                result.get('management_assessment'),
                convert_numpy_types(result.get('composite_ai_score')),
                result.get('model_used'),
            ))
            conn.commit()
            cur.close()
            return True
        except Exception as e:
            print(f"Error saving AI analysis for {result.get('ticker', 'unknown')}: {e}")
            try:
                self._get_conn().rollback()
            except:
                pass
            return False

    def fetch_ai_analysis(self, ticker: str) -> Optional[Dict[str, Any]]:
        """Fetch the most recent AI analysis for a ticker."""
        try:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT * FROM mosee_ai_analyses
                WHERE ticker = %s
                ORDER BY analysis_date DESC
                LIMIT 1
            """, (ticker,))
            row = cur.fetchone()
            cur.close()
            return dict(row) if row else None
        except Exception as e:
            print(f"Error fetching AI analysis for {ticker}: {e}")
            return None

    def fetch_stock_metrics(self, ticker: str) -> Optional[Dict[str, Any]]:
        """Fetch the latest all_metrics and company info for a ticker."""
        try:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT ticker, company_name, industry, country, all_metrics
                FROM mosee_stock_analyses
                WHERE ticker = %s
                ORDER BY analysis_date DESC
                LIMIT 1
            """, (ticker,))
            row = cur.fetchone()
            cur.close()
            return dict(row) if row else None
        except Exception as e:
            print(f"Error fetching metrics for {ticker}: {e}")
            return None

    def save_batch_results(
        self, 
        run_id: str, 
        results: List[Dict[str, Any]],
        progress_callback: Optional[callable] = None
    ) -> int:
        """Save multiple analysis results."""
        saved_count = 0
        total = len(results)
        
        for i, result in enumerate(results):
            if self.save_analysis_result(run_id, result):
                saved_count += 1
            
            if progress_callback:
                progress_callback(i + 1, total)

        return saved_count

    # ===== Verdict Outcomes (prospective validation ledger) =====

    def enroll_verdict_outcome(
        self,
        *,
        ticker: str,
        run_id: Optional[str],
        verdict: str,
        entry_price_native: Optional[float],
        entry_currency: Optional[str],
        fx_native_to_eur: Optional[float],
        entry_price_usd: Optional[float],
        quality_grade: Optional[str] = None,
        quality_score: Optional[float] = None,
        margin_of_safety: Optional[float] = None,
        confidence_score: Optional[float] = None,
        barrier_up: float = 1.00,
        barrier_down: float = -0.50,
        horizon_days: int = 1826,
        benchmark_ticker: str = 'ACWI',
    ) -> Optional[str]:
        """
        Enroll a verdict into the prospective outcomes ledger (D1 rule).

        Skips (returns None) when the verdict is 'INSUFFICIENT DATA' (not a
        signal) or when it is unchanged from the ticker's most recently enrolled
        outcome (a restated bet, not a new one). Idempotent on (ticker,
        entry_analysis_date) via ON CONFLICT DO NOTHING. Never crashes the run
        loop — errors print + rollback + return None (save_analysis_result style).
        """
        # INSUFFICIENT DATA never enrolls (also enforced by the table CHECK).
        if not verdict or verdict == 'INSUFFICIENT DATA':
            return None
        try:
            conn = self._get_conn()
            cur = conn.cursor()

            # D1: skip if the ticker's most recently enrolled verdict is unchanged.
            cur.execute(
                """
                SELECT verdict FROM mosee_verdict_outcomes
                WHERE ticker = %s
                ORDER BY entry_analysis_date DESC, created_at DESC
                LIMIT 1
                """,
                (ticker,),
            )
            last = cur.fetchone()
            if last and last['verdict'] == verdict:
                cur.close()
                return None

            native = convert_numpy_types(entry_price_native)
            fx = convert_numpy_types(fx_native_to_eur)
            # entry_price_eur = native × fx, NULL-safe (never fabricated).
            entry_price_eur = native * fx if (native is not None and fx is not None) else None

            cur.execute(
                """
                INSERT INTO mosee_verdict_outcomes (
                    ticker, entry_analysis_date, analysis_id, run_id, verdict,
                    quality_grade, quality_score, margin_of_safety, confidence_score,
                    entry_price_native, entry_currency, fx_native_to_eur, entry_price_eur, entry_price_usd,
                    barrier_up, barrier_down, horizon_days, expiry_date, benchmark_ticker
                )
                SELECT
                    %s, CURRENT_DATE,
                    (SELECT id FROM mosee_stock_analyses
                     WHERE ticker = %s AND analysis_date = CURRENT_DATE
                     ORDER BY updated_at DESC LIMIT 1),
                    %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, CURRENT_DATE + %s, %s
                ON CONFLICT (ticker, entry_analysis_date) DO NOTHING
                RETURNING id
                """,
                (
                    ticker, ticker, run_id, verdict,
                    quality_grade, convert_numpy_types(quality_score),
                    convert_numpy_types(margin_of_safety), convert_numpy_types(confidence_score),
                    native, entry_currency, fx, convert_numpy_types(entry_price_eur),
                    convert_numpy_types(entry_price_usd),
                    convert_numpy_types(barrier_up), convert_numpy_types(barrier_down),
                    int(horizon_days), int(horizon_days), benchmark_ticker,
                ),
            )
            row = cur.fetchone()
            conn.commit()
            cur.close()
            return str(row['id']) if row else None

        except Exception as e:
            print(f"  [warn] outcome enrollment failed for {ticker}: {e}")
            try:
                self._get_conn().rollback()
            except Exception:
                pass
            return None

    def get_open_outcomes(self) -> List[Dict[str, Any]]:
        """All status='OPEN' rows, ordered by ticker — input set for the marker."""
        try:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute(
                "SELECT * FROM mosee_verdict_outcomes WHERE status = 'OPEN' ORDER BY ticker"
            )
            rows = cur.fetchall()
            cur.close()
            return [dict(r) for r in rows]
        except Exception as e:
            print(f"Error fetching open outcomes: {e}")
            try:
                self._get_conn().rollback()
            except Exception:
                pass
            return []

    def mark_outcome_progress(
        self,
        outcome_id: str,
        *,
        last_mark_date: date,
        last_return: float,
        max_drawdown: Optional[float],
        mark_source: str,
    ) -> bool:
        """An OPEN row survived another mark: refresh last_* fields, clear the
        blocked state. Guarded WHERE status='OPEN' (never touches terminal rows)."""
        try:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE mosee_verdict_outcomes
                SET last_marked_at = now(),
                    last_mark_date = %s,
                    last_return = %s,
                    max_drawdown = %s,
                    mark_source = %s,
                    consecutive_blocked_marks = 0,
                    mark_blocked_reason = NULL,
                    updated_at = now()
                WHERE id = %s AND status = 'OPEN'
                """,
                (last_mark_date, convert_numpy_types(last_return),
                 convert_numpy_types(max_drawdown), mark_source, outcome_id),
            )
            conn.commit()
            ok = cur.rowcount > 0
            cur.close()
            return ok
        except Exception as e:
            print(f"Error marking progress for outcome {outcome_id}: {e}")
            try:
                self._get_conn().rollback()
            except Exception:
                pass
            return False

    def mark_outcome_blocked(self, outcome_id: str, reason: str) -> bool:
        """Record WHY a mark could not be completed. Increments the consecutive
        counter, stamps last_marked_at, never touches return fields. Guarded to
        OPEN rows."""
        try:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE mosee_verdict_outcomes
                SET mark_blocked_reason = %s,
                    consecutive_blocked_marks = consecutive_blocked_marks + 1,
                    last_marked_at = now(),
                    updated_at = now()
                WHERE id = %s AND status = 'OPEN'
                """,
                (reason, outcome_id),
            )
            conn.commit()
            ok = cur.rowcount > 0
            cur.close()
            return ok
        except Exception as e:
            print(f"Error blocking outcome {outcome_id}: {e}")
            try:
                self._get_conn().rollback()
            except Exception:
                pass
            return False

    def label_outcome(
        self,
        outcome_id: str,
        *,
        status: str,
        label_date: date,
        time_to_barrier_days: int,
        terminal_return: float,
        max_drawdown: Optional[float],
        benchmark_return: Optional[float],
        mark_source: str,
    ) -> bool:
        """Terminal transition (PT_HIT/STOP_HIT/EXPIRED/DELISTED/ACQUIRED).
        Guarded WHERE status='OPEN' so a labeled row can never be re-labeled by a
        re-run."""
        try:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE mosee_verdict_outcomes
                SET status = %s,
                    label_date = %s,
                    time_to_barrier_days = %s,
                    terminal_return = %s,
                    max_drawdown = %s,
                    benchmark_return = %s,
                    mark_source = %s,
                    last_marked_at = now(),
                    last_mark_date = %s,
                    last_return = %s,
                    consecutive_blocked_marks = 0,
                    mark_blocked_reason = NULL,
                    updated_at = now()
                WHERE id = %s AND status = 'OPEN'
                """,
                (status, label_date, int(time_to_barrier_days),
                 convert_numpy_types(terminal_return), convert_numpy_types(max_drawdown),
                 convert_numpy_types(benchmark_return), mark_source,
                 label_date, convert_numpy_types(terminal_return), outcome_id),
            )
            conn.commit()
            ok = cur.rowcount > 0
            cur.close()
            return ok
        except Exception as e:
            print(f"Error labeling outcome {outcome_id}: {e}")
            try:
                self._get_conn().rollback()
            except Exception:
                pass
            return False

    def backfill_entry_fx(self, outcome_id: str, *, fx_native_to_eur: float) -> bool:
        """Fill entry FX (and derive entry_price_eur) on a row enrolled with NULL
        FX, once historical FX for the entry date becomes resolvable. Guarded
        WHERE fx_native_to_eur IS NULL — a historical lookup, never fabrication."""
        try:
            fx = convert_numpy_types(fx_native_to_eur)
            if fx is None:
                return False
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE mosee_verdict_outcomes
                SET fx_native_to_eur = %s,
                    entry_price_eur = CASE
                        WHEN entry_price_native IS NOT NULL THEN entry_price_native * %s
                        ELSE NULL END,
                    updated_at = now()
                WHERE id = %s AND fx_native_to_eur IS NULL
                """,
                (fx, fx, outcome_id),
            )
            conn.commit()
            ok = cur.rowcount > 0
            cur.close()
            return ok
        except Exception as e:
            print(f"Error backfilling entry FX for outcome {outcome_id}: {e}")
            try:
                self._get_conn().rollback()
            except Exception:
                pass
            return False


def get_client() -> MOSEEDatabaseClient:
    """Get a configured MOSEE database client."""
    return MOSEEDatabaseClient()
