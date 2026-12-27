(fileName as text) as table =>
let
    Root = "C:\BankingProcessIntelligence\data\dashboard_ready",
    Source = Csv.Document(File.Contents(Root & "\" & fileName & ".csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true])
in
    Headers

