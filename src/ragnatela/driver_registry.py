"""Initial XAU driver hypotheses; definitions only, with no measured results."""

from __future__ import annotations

from ragnatela.contracts import AvailabilityPrecision as Precision, EvidenceAuthority as Evidence, InstrumentKind
from ragnatela.hypotheses import (
    Channel, Driver, ExpectedSign as Sign, Feasibility, Horizon, HorizonPlan,
    Hypothesis, Relationship as Relation, ResearchRegistry, ResearchStatus as Priority,
    SourceStatus as Source,
)


_R1 = Feasibility.R1_R2_RESEARCH_ONLY
_NO = Feasibility.UNSUPPORTED
_HIST = Evidence.HISTORICAL_PROVIDER_REPRESENTATION
_PIT = Evidence.POINT_IN_TIME_CERTIFIED
_PROMOTE = (
    "Point-in-time-safe source and availability evidence supports the proposed horizon.",
    "Adequate sample and robustness/out-of-sample stability are demonstrated.",
    "Incremental information survives correlated-driver controls and session/regime review.",
    "Source access, retention and licensing constraints are acceptable.",
)
_REJECT = (
    "The proposed association is absent, unstable or fails out-of-sample review.",
    "No incremental value remains after redundant drivers or confounders are controlled.",
    "Missingness, look-ahead, source unavailability or licensing burden prevents safe testing.",
    "The relationship is too fragile across proposed sessions or regimes.",
)


def _plan(horizon: Horizon, precision: Precision, evidence: Evidence,
          feasibility: Feasibility, limit: str) -> HorizonPlan:
    return HorizonPlan(horizon, precision, evidence, feasibility, limit)


_METAL_M5 = _plan(Horizon.INTRADAY, Precision.CANDLE_CLOSE, _HIST, _R1,
                  "Only paired completed M5 historical representations with external receipts; not point-in-time-certified OHLC.")
_METAL_SESSION = _plan(Horizon.SESSION, Precision.CANDLE_CLOSE, _PIT, _NO,
                       "Canonical London/New York sessions and point-in-time metal history are not established.")
_BOARD_DAILY = _plan(Horizon.DAILY, Precision.DATE_LEVEL, _HIST, _R1,
                     "Prior-date stale Board facts only; same-date intraday and release-time ordering are unavailable.")
_BOARD_MULTI = _plan(Horizon.MULTI_DAY, Precision.DATE_LEVEL, _HIST, _R1,
                     "Only pinned historical Board representations with explicit prior-date policy; adequate samples remain unproved.")
_BOARD_INTRADAY = _plan(Horizon.INTRADAY, Precision.EXACT_TIMESTAMP, _PIT, _NO,
                        "Date-level Board facts cannot establish same-day intraday knowledge time.")
_FUTURE_DAILY = _plan(Horizon.DAILY, Precision.DATE_LEVEL, _PIT, _NO,
                      "No R1/R2 mapped source, vintage, retention and point-in-time availability for this candidate.")
_FUTURE_INTRADAY = _plan(Horizon.INTRADAY, Precision.CANDLE_CLOSE, _PIT, _NO,
                         "No completed, synchronized and point-in-time-qualified source for this candidate.")


DRIVERS = (
    Driver("XAGUSD", Channel.PRECIOUS_METALS, InstrumentKind.OBSERVED, Source.HISTORICAL_REPRESENTATION,
           Priority.CORE_RESEARCH, "OANDA XAG_USD midpoint M5", "Shared precious-metal demand may produce confirmation or divergence worth testing.",
           "R1-R4 local receipt boundary; R2 alignment", ("XAUUSD common USD quote", "Metal-specific industrial demand")),
    Driver("US02Y", Channel.RATES, InstrumentKind.OBSERVED, Source.HISTORICAL_REPRESENTATION,
           Priority.CORE_RESEARCH, "Board H.15 two-year nominal constant maturity; DGS2 crosswalk",
           "Front-end policy repricing may coincide with changes in gold opportunity cost.",
           "R1-R2 Board H.15 mapping", ("US10Y", "US10Y_REAL", "Policy event timing")),
    Driver("US10Y", Channel.RATES, InstrumentKind.OBSERVED, Source.HISTORICAL_REPRESENTATION,
           Priority.CORE_RESEARCH, "Board H.15 ten-year nominal constant maturity; DGS10 crosswalk",
           "Long-end nominal rates may reflect growth and inflation components relevant to gold.",
           "R1-R2 Board H.15 mapping", ("US02Y", "US10Y_REAL", "Inflation expectations")),
    Driver("US10Y_REAL", Channel.RATES, InstrumentKind.OBSERVED, Source.HISTORICAL_REPRESENTATION,
           Priority.CORE_RESEARCH, "Board H.15 ten-year inflation-indexed Treasury yield; DFII10 crosswalk",
           "Observed inflation-indexed yield may isolate a different opportunity-cost component.",
           "R1-R2 Board H.15 mapping", ("US10Y", "Inflation expectations", "TIPS liquidity")),
    Driver("USD_INDEX_PROXY_FED_BROAD", Channel.USD, InstrumentKind.OBSERVED, Source.HISTORICAL_REPRESENTATION,
           Priority.CORE_RESEARCH, "Board H.10 nominal broad-dollar index; DTWEXBGS crosswalk",
           "Broad USD moves may coincide with USD-denominated gold repricing; basket and release lag matter.",
           "R1-R2 Board H.10 mapping", ("DXY", "US rates", "Global risk")),
    Driver("DXY", Channel.USD, InstrumentKind.OBSERVED, Source.DEFERRED, Priority.DEFERRED,
           "ICE U.S. Dollar Index only", "A distinct proprietary USD basket could carry incremental information over the Fed proxy.",
           "R1-R source audit; ICE access/retention authority unverified", ("USD_INDEX_PROXY_FED_BROAD",)),
    Driver("US10Y2Y", Channel.RATES, InstrumentKind.DERIVED, Source.DERIVED_CANDIDATE, Priority.CANDIDATE,
           "Synchronized US10Y minus US02Y; T10Y2Y is a separate provider series",
           "Curve slope might distinguish rate-composition episodes from parallel shifts.",
           "R0 candidate inventory; no R3 calculation", ("US02Y", "US10Y")),
    Driver("US10Y_BREAKEVEN", Channel.INFLATION_EXPECTATIONS, InstrumentKind.OBSERVED, Source.SOURCE_CANDIDATE,
           Priority.CANDIDATE, "Exact ten-year breakeven series to qualify; T10YIE is a candidate crosswalk",
           "Inflation compensation may help distinguish nominal and real-rate episodes.",
           "R0 and R-1 FRED identifier audits; no qualified vintage", ("US10Y", "US10Y_REAL", "Inflation risk premium")),
    Driver("GSR", Channel.PRECIOUS_METALS, InstrumentKind.DERIVED, Source.DERIVED_CANDIDATE, Priority.CANDIDATE,
           "Future XAUUSD/XAGUSD ratio with synchronized price authority",
           "Relative metal pricing may distinguish gold-specific from common-metal episodes.",
           "R0 candidate inventory; no R3 calculation", ("XAGUSD", "Common USD quote")),
    Driver("SPX", Channel.RISK, InstrumentKind.OBSERVED, Source.SOURCE_CANDIDATE, Priority.CANDIDATE,
           "S&P 500 index; exact feed and timestamp authority unqualified",
           "Equity drawdowns may condition gold association, with both safe-haven and liquidation outcomes possible.",
           "R0 candidate inventory; no R1 source", ("NASDAQ", "VIX", "USD liquidity")),
    Driver("NASDAQ", Channel.RISK, InstrumentKind.OBSERVED, Source.SOURCE_CANDIDATE, Priority.CANDIDATE,
           "Nasdaq index; exact series/feed unqualified",
           "Growth-sensitive equity moves may add context beyond broad equities if incremental information exists.",
           "R0 candidate inventory; no R1 source", ("SPX", "Rates duration")),
    Driver("VIX", Channel.RISK, InstrumentKind.OBSERVED, Source.SOURCE_CANDIDATE, Priority.CANDIDATE,
           "CBOE VIX index; historical source and rights unqualified",
           "Equity volatility may condition gold behavior during stress or liquidation.",
           "R0 candidate inventory; no R1 source", ("SPX", "Risk event timing")),
    Driver("MOVE", Channel.RISK, InstrumentKind.OBSERVED, Source.DEFERRED, Priority.DEFERRED,
           "ICE BofA MOVE Index; access and retention authority unverified",
           "Rates volatility may distinguish rate-driven gold episodes if source access permits testing.",
           "R0 candidate inventory; proprietary source review pending", ("US10Y", "VIX")),
)


def _hypothesis(identifier: str, driver: Driver, relation: Relation, sign: Sign,
                plans: tuple[HorizonPlan, ...], test: str, null: str,
                *, sessions: tuple[str, ...] = (), regimes: tuple[str, ...] = ()) -> Hypothesis:
    return Hypothesis(identifier, "1.0.0", "XAUUSD", driver.driver_id, driver.channel,
                      relation, sign, plans, driver.rationale, test, null,
                      _REJECT, _PROMOTE, driver.provenance,
                      sessions, regimes, driver.confounders)


_D = {driver.driver_id: driver for driver in DRIVERS}
HYPOTHESES = (
    _hypothesis("XAG_CONFIRMATION", _D["XAGUSD"], Relation.CONFIRMATION, Sign.POSITIVE,
                (_METAL_M5, _METAL_SESSION),
                "Paired completed XAG and XAU moves agree more often than a predeclared independence benchmark.",
                "Paired XAG moves add no confirmation of contemporaneous XAU moves beyond the benchmark.",
                sessions=("London and New York windows require later canonical session rules.",)),
    _hypothesis("XAG_RELATIVE_STRENGTH", _D["XAGUSD"], Relation.RELATIVE_STRENGTH, Sign.UNSPECIFIED,
                (_METAL_M5,), "Relative XAG strength separates later XAU outcomes after common-metal movement is controlled.",
                "Relative XAG strength does not separate later XAU outcomes after common movement controls."),
    _hypothesis("XAG_DIVERGENCE", _D["XAGUSD"], Relation.DIVERGENCE, Sign.REGIME_DEPENDENT,
                (_METAL_M5,), "XAG/XAU disagreement is followed by different XAU outcomes than agreement in predeclared regimes.",
                "XAG/XAU disagreement has no stable conditional difference in later XAU outcomes.",
                regimes=("Regimes must be defined before outcome testing in R8.",)),
    _hypothesis("XAG_LEAD_LAG", _D["XAGUSD"], Relation.LAGGED_ASSOCIATION, Sign.UNSPECIFIED,
                (_METAL_M5,), "Earlier completed XAG moves contain incremental information for later XAU moves.",
                "Earlier completed XAG moves add no information for later XAU moves after XAU history is controlled."),
    _hypothesis("US02Y_POLICY", _D["US02Y"], Relation.LAGGED_ASSOCIATION, Sign.REGIME_DEPENDENT,
                (_BOARD_DAILY, _BOARD_INTRADAY),
                "Prior-known two-year yield changes relate to subsequent daily XAU moves in policy-sensitive episodes.",
                "Prior-known two-year yield changes have no stable incremental daily XAU association.",
                regimes=("Policy-sensitive episodes require a later prespecified rule.",)),
    _hypothesis("US10Y_NOMINAL", _D["US10Y"], Relation.LAGGED_ASSOCIATION, Sign.UNSPECIFIED,
                (_BOARD_DAILY, _BOARD_MULTI),
                "Prior-known long nominal yield changes relate to later XAU moves after front-end rates are controlled.",
                "Long nominal yields add no stable XAU association after front-end rate controls."),
    _hypothesis("US10Y_REAL_OPPORTUNITY_COST", _D["US10Y_REAL"], Relation.LAGGED_ASSOCIATION, Sign.NEGATIVE,
                (_BOARD_DAILY, _BOARD_INTRADAY),
                "Prior-known observed real-yield rises precede weaker daily XAU moves in prespecified samples.",
                "Real-yield rises do not precede weaker XAU moves after nominal-rate and regime controls."),
    _hypothesis("FED_BROAD_USD_INVERSE", _D["USD_INDEX_PROXY_FED_BROAD"], Relation.CONTEMPORANEOUS_ASSOCIATION, Sign.NEGATIVE,
                (_BOARD_DAILY, _BOARD_INTRADAY),
                "Prior-date broad-dollar changes and XAU changes show an inverse daily association under a declared alignment.",
                "The prior-date broad-dollar proxy has no stable inverse XAU association."),
    _hypothesis("FED_BROAD_USD_HORIZON", _D["USD_INDEX_PROXY_FED_BROAD"], Relation.LAGGED_ASSOCIATION, Sign.UNSPECIFIED,
                (_BOARD_DAILY, _BOARD_MULTI),
                "Broad-dollar association with XAU differs between daily and multi-day horizons.",
                "Broad-dollar association does not differ reliably by declared horizon."),
    _hypothesis("FED_BROAD_USD_DECOUPLING", _D["USD_INDEX_PROXY_FED_BROAD"], Relation.REGIME_CONDITIONING, Sign.REGIME_DEPENDENT,
                (_BOARD_DAILY,),
                "The broad-dollar/XAU association weakens or reverses in prespecified stress regimes.",
                "Prespecified regimes do not change the broad-dollar/XAU association reliably.",
                regimes=("Stress regimes require a later prespecified R8 definition.",)),
    _hypothesis("DXY_INCREMENTAL", _D["DXY"], Relation.LAGGED_ASSOCIATION, Sign.UNSPECIFIED,
                (_FUTURE_INTRADAY, _FUTURE_DAILY),
                "Licensed ICE DXY history adds XAU information beyond the distinct Fed broad-dollar proxy.",
                "ICE DXY adds no XAU information after Fed proxy and rate controls."),
    _hypothesis("CURVE_SLOPE_CONTEXT", _D["US10Y2Y"], Relation.REGIME_CONDITIONING, Sign.UNSPECIFIED,
                (_FUTURE_DAILY,), "A synchronized ten-year minus two-year slope conditions rate/XAU association.",
                "Curve slope does not alter rate/XAU association after its component yields are controlled."),
    _hypothesis("BREAKEVEN_CONTEXT", _D["US10Y_BREAKEVEN"], Relation.LAGGED_ASSOCIATION, Sign.UNSPECIFIED,
                (_FUTURE_DAILY,), "A qualified breakeven series adds XAU context beyond nominal and observed real yields.",
                "Breakeven adds no XAU information beyond nominal and observed real yields."),
    _hypothesis("GSR_RELATIVE_CONTEXT", _D["GSR"], Relation.REGIME_CONDITIONING, Sign.UNSPECIFIED,
                (_FUTURE_DAILY,), "A synchronized gold/silver ratio distinguishes gold-specific from shared-metal episodes.",
                "Gold/silver ratio adds no information beyond its XAU and XAG components."),
    _hypothesis("SPX_STRESS_CONTEXT", _D["SPX"], Relation.REGIME_CONDITIONING, Sign.REGIME_DEPENDENT,
                (_FUTURE_INTRADAY, _FUTURE_DAILY),
                "Equity stress conditions XAU association differently in haven and liquidation episodes.",
                "Prespecified equity-stress episodes do not change XAU association reliably."),
    _hypothesis("NASDAQ_INCREMENTAL", _D["NASDAQ"], Relation.LAGGED_ASSOCIATION, Sign.UNSPECIFIED,
                (_FUTURE_DAILY,), "Nasdaq changes add XAU context after broad equity and rates controls.",
                "Nasdaq adds no XAU information after broad equity and rates controls."),
    _hypothesis("VIX_STRESS_CONTEXT", _D["VIX"], Relation.REGIME_CONDITIONING, Sign.REGIME_DEPENDENT,
                (_FUTURE_DAILY,), "Equity volatility conditions the XAU association in prespecified stress episodes.",
                "VIX-defined episodes do not change XAU association after equity controls."),
    _hypothesis("MOVE_RATES_VOL_CONTEXT", _D["MOVE"], Relation.REGIME_CONDITIONING, Sign.UNSPECIFIED,
                (_FUTURE_DAILY,), "Licensed rates-volatility history distinguishes gold responses to unstable rate moves.",
                "MOVE adds no XAU context after rate-level and equity-volatility controls."),
)


REGISTRY = ResearchRegistry("1.0.0", DRIVERS, HYPOTHESES)
