
USE ECommerceDW;
GO

-- Ensure the ETL schema exists
IF SCHEMA_ID(N'etl') IS NULL
    EXEC(N'CREATE SCHEMA etl');
GO

-- Create the batch log only if it does not exist
IF OBJECT_ID(N'etl.ETL_Batch_Log', N'U') IS NULL
BEGIN
    CREATE TABLE etl.ETL_Batch_Log
    (
        BatchName NVARCHAR(50) NOT NULL,

        OrdersFile NVARCHAR(260) NOT NULL,
        OrderItemsFile NVARCHAR(260) NOT NULL,

        Status VARCHAR(20) NOT NULL,

        OrdersRowsRead INT NOT NULL
            CONSTRAINT DF_ETL_Batch_OrdersRowsRead DEFAULT (0),

        OrderItemsRowsRead INT NOT NULL
            CONSTRAINT DF_ETL_Batch_OrderItemsRowsRead DEFAULT (0),

        RowsInserted INT NOT NULL
            CONSTRAINT DF_ETL_Batch_RowsInserted DEFAULT (0),

        RowsQuarantined INT NOT NULL
            CONSTRAINT DF_ETL_Batch_RowsQuarantined DEFAULT (0),

        RowsSkipped INT NOT NULL
            CONSTRAINT DF_ETL_Batch_RowsSkipped DEFAULT (0),

        StartedAtUtc DATETIME2(0) NOT NULL
            CONSTRAINT DF_ETL_Batch_StartedAt
            DEFAULT (SYSUTCDATETIME()),

        CompletedAtUtc DATETIME2(0) NULL,

        ErrorMessage NVARCHAR(MAX) NULL,

        CONSTRAINT PK_ETL_Batch_Log
            PRIMARY KEY (BatchName),

        CONSTRAINT CK_ETL_Batch_Status
            CHECK (Status IN ('Processing', 'Success', 'Failed')),

        CONSTRAINT CK_ETL_Batch_Counts
            CHECK (
                OrdersRowsRead >= 0
                AND OrderItemsRowsRead >= 0
                AND RowsInserted >= 0
                AND RowsQuarantined >= 0
                AND RowsSkipped >= 0
            )
    );
END;
GO

-- Verify the table
SELECT
    s.name AS SchemaName,
    t.name AS TableName
FROM sys.tables t
JOIN sys.schemas s
    ON t.schema_id = s.schema_id
WHERE s.name = 'etl'
  AND t.name = 'ETL_Batch_Log';
GO

-- Verify the project schemas
SELECT name AS SchemaName
FROM sys.schemas
WHERE name IN ('dw', 'etl', 'analytics')
ORDER BY name;
GO
