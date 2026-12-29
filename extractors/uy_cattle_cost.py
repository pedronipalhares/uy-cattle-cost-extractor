import pandas as pd
import requests as rq
import ssl
import urllib3
import warnings
import logging
from io import BytesIO
from urllib3.util.ssl_ import create_urllib3_context
from pathlib import Path
from typing import Dict
import os
import sys

# Add the parent directory to the Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from import_utils import ensure_datasets_dir, save_dataset

# Offline compatibility (tolerant import).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from offline_io import track_run, record_series  # noqa: E402
OFFLINE_ENABLED = True

# Disable warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
warnings.simplefilter(action='ignore', category=FutureWarning)
warnings.filterwarnings("ignore")

class TLSAdapter(rq.adapters.HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        context = create_urllib3_context()
        context.check_hostname=True
        context.verify_mode = ssl.CERT_REQUIRED
        kwargs['ssl_context'] = context
        return super(TLSAdapter, self).init_poolmanager(*args, **kwargs)

class UruguayCattleCostExtractor:
    def __init__(self):
        self.headers = {
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Connection': 'keep-alive',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        self.base_url = 'https://www.inac.uy/innovaportal/file/10952/1/webinac---serie-semanal-precios-de-hacienda.xlsx'
        self.session = rq.Session()
        self.session.mount('https://', TLSAdapter())

    def extract_data(self) -> pd.DataFrame:
        """Extract Uruguay cattle cost data"""
        print('Extracting Uruguay cattle cost data...')

        # Download and read the Excel file
        response = self.session.get(self.base_url, verify=True, headers=self.headers)
        response.raise_for_status()
        df = pd.read_excel(BytesIO(response.content), skiprows=12, engine='openpyxl')

        # Filter and rename columns
        df = df.filter(['Sem_Fin', 'Cuarta-ValCorrientes45-Puesto-USD/kg'], axis=1)
        df.columns = ['Date', 'Cost_Meat_Packer_USD_kg']

        # Filter out invalid values
        df = df[df.Cost_Meat_Packer_USD_kg > 0]

        return df

    def save_data(self, data: pd.DataFrame, filename: str = 'UY_CATTLE_COST.csv') -> None:
        """Save the extracted data to a CSV file"""
        print(f'Saving data to {filename}...')
        datasets_dir = ensure_datasets_dir()
        filepath = datasets_dir / filename
        save_dataset(data, filepath, index=False)
        print(f'Data saved to {filepath}')

def run():
    """Entry point with Offline compatibility.

    Single metric: Cost_Meat_Packer_USD_kg. series_id 'UY_CATTLE_COST'.
    """
    with track_run("uy_cattle_cost") as stats:
        extractor = UruguayCattleCostExtractor()
        df = extractor.extract_data()
        extractor.save_data(df)
        if df is None or df.empty:
            return df
        long = df.copy()
        long["date"] = pd.to_datetime(long["Date"]).dt.date
        long["value"] = pd.to_numeric(long["Cost_Meat_Packer_USD_kg"], errors="coerce")
        long = long.dropna(subset=["value"])[["date", "value"]]
        if not long.empty:
            result = record_series(long, series_id="UY_CATTLE_COST", run_id=stats["run_id"])
            stats["rows_written"] += result.rows_written
            stats["rows_added"] += result.rows_added
            stats["rows_revised"] += result.rows_revised
        return df


def main():
    """Main function to run the extractor"""
    run()

if __name__ == "__main__":
    main()
