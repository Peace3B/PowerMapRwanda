"""
Generate synthetic weather dataset per spec 3.3.4.3
416 sectors × 6-hour timesteps × 3 years
"""
import numpy as np
import pandas as pd
from pathlib import Path

SECTORS = 416
TIMESTEPS = 26_208  # 3 years at 6-hour resolution
OUTPUT = Path(__file__).resolve().parents[1] / "artifacts" / "synthetic_weather.csv"


def generate_weather(n_sectors: int = SECTORS, n_timesteps: int = 365 * 4 * 3) -> pd.DataFrame:
    np.random.seed(42)
    start = pd.Timestamp("2023-01-01")
    timestamps = pd.date_range(start, periods=n_timesteps, freq="6h")

    records = []
    base_temp = 19.0

    for sector_id in range(1, n_sectors + 1):
        elevation = np.random.uniform(1000, 2500)
        temp_adj = -0.0065 * (elevation - 1500)

        prev_rain = 0.0
        for ts in timestamps:
            month = ts.month
            # Rainy seasons: Mar-May, Oct-Dec
            season_factor = 1.5 if month in (3, 4, 5, 10, 11, 12) else 0.4
            rainfall = max(0, np.random.exponential(2.0 * season_factor * (elevation / 1500)))
            # Spatial autocorrelation via AR(1)
            rainfall = 0.6 * prev_rain + 0.4 * rainfall
            prev_rain = rainfall

            lightning = min(1.0, max(0, 0.7 * (rainfall / 10) + np.random.normal(0, 0.1)))
            if 14 <= ts.hour <= 18:
                lightning = min(1.0, lightning * 1.5)

            wind = np.random.weibull(2.0) * 12 * (elevation / 1500)
            temp = base_temp + temp_adj + 3 * np.sin(2 * np.pi * ts.dayofyear / 365) + np.random.normal(0, 0.5)

            records.append({
                "sector_id": sector_id,
                "timestamp": ts.isoformat(),
                "rainfall_intensity_mm_h": round(rainfall, 3),
                "lightning_probability": round(lightning, 3),
                "wind_speed_kmh": round(wind, 2),
                "temperature_c": round(temp, 2),
            })

    return pd.DataFrame(records)


if __name__ == "__main__":
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    # Demo subset for fast startup
    df = generate_weather(n_sectors=30, n_timesteps=365 * 4)
    df.to_csv(OUTPUT, index=False)
    print(f"Saved {len(df)} records to {OUTPUT}")
