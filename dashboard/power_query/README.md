# Power Query connections

The PBIX and TMDL partitions each use Csv.Document with UTF-8 encoding and explicit column types. LoadCsv.pq is a reusable source helper. Set its Root to the dashboard_ready directory and invoke it with a CSV stem. Apply the types shown in the corresponding TMDL partition.
