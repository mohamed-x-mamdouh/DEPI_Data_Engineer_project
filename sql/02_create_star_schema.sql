/*
    E-Commerce Pipeline - Star Schema DDL
    Target database: ECommerceDW
    Schemas: dw, etl, analytics (created in the earlier setup step)

    Safe to re-run: creates missing objects only and seeds Unknown members
    only when they do not already exist.
*/

USE ECommerceDW;
GO

SET NOCOUNT ON;
GO

/* Confirm prerequisite schemas */
IF SCHEMA_ID(N'dw') IS NULL
    THROW 50001, 'Required schema dw does not exist.', 1;

/* ============================
   1. Dimension: Customer
   ============================ */
IF OBJECT_ID(N'dw.Dim_Customer', N'U') IS NULL
BEGIN
    CREATE TABLE dw.Dim_Customer
    (
        CustomerKey INT IDENTITY(1,1) NOT NULL,
        CustomerID NVARCHAR(20) NULL,
        FirstName NVARCHAR(100) NULL,
        LastName NVARCHAR(100) NULL,
        Email NVARCHAR(255) NULL,
        Phone NVARCHAR(30) NULL,
        City NVARCHAR(100) NULL,
        Country NVARCHAR(100) NULL,
        SignupDate DATE NULL,

        CONSTRAINT PK_Dim_Customer
            PRIMARY KEY CLUSTERED (CustomerKey),

        CONSTRAINT CK_Dim_Customer_UnknownOrHasSourceID
            CHECK (CustomerKey = 0 OR CustomerID IS NOT NULL)
    );
END;
GO

IF NOT EXISTS
(
    SELECT 1
    FROM sys.indexes
    WHERE object_id = OBJECT_ID(N'dw.Dim_Customer')
      AND name = N'UX_Dim_Customer_CustomerID'
)
BEGIN
    CREATE UNIQUE INDEX UX_Dim_Customer_CustomerID
        ON dw.Dim_Customer(CustomerID)
        WHERE CustomerID IS NOT NULL;
END;
GO

/* Seed the Unknown Customer member using the reserved surrogate key 0 */
IF NOT EXISTS (SELECT 1 FROM dw.Dim_Customer WHERE CustomerKey = 0)
BEGIN
    SET IDENTITY_INSERT dw.Dim_Customer ON;

    INSERT INTO dw.Dim_Customer
    (
        CustomerKey, CustomerID, FirstName, LastName,
        Email, Phone, City, Country, SignupDate
    )
    VALUES
    (
        0, NULL, N'Unknown', N'Customer',
        NULL, NULL, NULL, NULL, NULL
    );

    SET IDENTITY_INSERT dw.Dim_Customer OFF;
END;
GO

/* ============================
   2. Dimension: Product
   ============================ */
IF OBJECT_ID(N'dw.Dim_Product', N'U') IS NULL
BEGIN
    CREATE TABLE dw.Dim_Product
    (
        ProductKey INT IDENTITY(1,1) NOT NULL,
        ProductID NVARCHAR(20) NULL,
        ProductName NVARCHAR(100) NULL,
        Brand NVARCHAR(100) NULL,
        Category NVARCHAR(100) NULL,
        Description NVARCHAR(500) NULL,
        SKU NVARCHAR(50) NULL,
        CatalogPrice DECIMAL(18,2) NULL,
        DiscountPercentage DECIMAL(5,2) NULL,
        Rating DECIMAL(4,2) NULL,
        Stock INT NULL,

        CONSTRAINT PK_Dim_Product
            PRIMARY KEY CLUSTERED (ProductKey),

        CONSTRAINT CK_Dim_Product_UnknownOrHasSourceID
            CHECK (ProductKey = 0 OR ProductID IS NOT NULL),

        CONSTRAINT CK_Dim_Product_CatalogPrice
            CHECK (CatalogPrice IS NULL OR CatalogPrice >= 0),

        CONSTRAINT CK_Dim_Product_DiscountPercentage
            CHECK (DiscountPercentage IS NULL OR DiscountPercentage BETWEEN 0 AND 100)
    );
END;
GO

IF NOT EXISTS
(
    SELECT 1
    FROM sys.indexes
    WHERE object_id = OBJECT_ID(N'dw.Dim_Product')
      AND name = N'UX_Dim_Product_ProductID'
)
BEGIN
    CREATE UNIQUE INDEX UX_Dim_Product_ProductID
        ON dw.Dim_Product(ProductID)
        WHERE ProductID IS NOT NULL;
END;
GO

/* Seed the Unknown Product member */
IF NOT EXISTS (SELECT 1 FROM dw.Dim_Product WHERE ProductKey = 0)
BEGIN
    SET IDENTITY_INSERT dw.Dim_Product ON;

    INSERT INTO dw.Dim_Product
    (
        ProductKey, ProductID, ProductName, Brand, Category,
        Description, SKU, CatalogPrice, DiscountPercentage, Rating, Stock
    )
    VALUES
    (
        0, NULL, N'Unknown Product', NULL, NULL,
        NULL, NULL, NULL, NULL, NULL, NULL
    );

    SET IDENTITY_INSERT dw.Dim_Product OFF;
END;
GO

/* ============================
   3. Dimension: Date
   DateKey is YYYYMMDD; 0 is reserved for Unknown Date.
   ============================ */
IF OBJECT_ID(N'dw.Dim_Date', N'U') IS NULL
BEGIN
    CREATE TABLE dw.Dim_Date
    (
        DateKey INT NOT NULL,
        FullDate DATE NULL,
        DayNumber TINYINT NULL,
        MonthNumber TINYINT NULL,
        MonthName NVARCHAR(20) NULL,
        QuarterNumber TINYINT NULL,
        YearNumber SMALLINT NULL,
        DayOfWeekNumber TINYINT NULL,
        DayName NVARCHAR(20) NULL,
        IsWeekend BIT NULL,

        CONSTRAINT PK_Dim_Date
            PRIMARY KEY CLUSTERED (DateKey),

        CONSTRAINT CK_Dim_Date_KeyAndDate
            CHECK
            (
                (DateKey = 0 AND FullDate IS NULL)
                OR
                (DateKey > 0 AND FullDate IS NOT NULL
                 AND DateKey = CONVERT(INT, CONVERT(CHAR(8), FullDate, 112)))
            )
    );
END;
GO

IF NOT EXISTS
(
    SELECT 1
    FROM sys.indexes
    WHERE object_id = OBJECT_ID(N'dw.Dim_Date')
      AND name = N'UX_Dim_Date_FullDate'
)
BEGIN
    CREATE UNIQUE INDEX UX_Dim_Date_FullDate
        ON dw.Dim_Date(FullDate)
        WHERE FullDate IS NOT NULL;
END;
GO

IF NOT EXISTS (SELECT 1 FROM dw.Dim_Date WHERE DateKey = 0)
BEGIN
    INSERT INTO dw.Dim_Date
    (
        DateKey, FullDate, DayNumber, MonthNumber, MonthName,
        QuarterNumber, YearNumber, DayOfWeekNumber, DayName, IsWeekend
    )
    VALUES
    (
        0, NULL, NULL, NULL, N'Unknown', NULL, NULL, NULL, N'Unknown', NULL
    );
END;
GO

/* ============================
   4. Fact: Sales
   Grain: one row per (Order_ID, Order_Line).

   SourceCustomerID and SourceProductID preserve the original source IDs
   when a dimension lookup resolves to the Unknown member (key 0).
   ============================ */
IF OBJECT_ID(N'dw.Fact_Sales', N'U') IS NULL
BEGIN
    CREATE TABLE dw.Fact_Sales
    (
        SalesKey BIGINT IDENTITY(1,1) NOT NULL,
        Order_ID NVARCHAR(20) NOT NULL,
        Order_Line INT NOT NULL,

        SourceCustomerID NVARCHAR(20) NOT NULL,
        SourceProductID NVARCHAR(20) NOT NULL,
        PaymentMethod NVARCHAR(50) NULL,

        CustomerKey INT NOT NULL,
        ProductKey INT NOT NULL,
        DateKey INT NOT NULL,

        Quantity DECIMAL(10,2) NOT NULL,
        UnitPrice DECIMAL(18,2) NOT NULL,
        DiscountPercent DECIMAL(5,2) NOT NULL,
        GrossSales DECIMAL(18,2) NOT NULL,
        DiscountAmount DECIMAL(18,2) NOT NULL,
        NetSales DECIMAL(18,2) NOT NULL,
        IsPriceImputed BIT NOT NULL
            CONSTRAINT DF_Fact_Sales_IsPriceImputed DEFAULT (0),

        CONSTRAINT PK_Fact_Sales
            PRIMARY KEY CLUSTERED (SalesKey),

        CONSTRAINT UQ_Fact_Sales_OrderID_OrderLine
            UNIQUE (Order_ID, Order_Line),

        CONSTRAINT FK_Fact_Sales_Dim_Customer
            FOREIGN KEY (CustomerKey)
            REFERENCES dw.Dim_Customer(CustomerKey),

        CONSTRAINT FK_Fact_Sales_Dim_Product
            FOREIGN KEY (ProductKey)
            REFERENCES dw.Dim_Product(ProductKey),

        CONSTRAINT FK_Fact_Sales_Dim_Date
            FOREIGN KEY (DateKey)
            REFERENCES dw.Dim_Date(DateKey),

        CONSTRAINT CK_Fact_Sales_OrderLine
            CHECK (Order_Line > 0),

        CONSTRAINT CK_Fact_Sales_Quantity
            CHECK (Quantity > 0),

        CONSTRAINT CK_Fact_Sales_UnitPrice
            CHECK (UnitPrice > 0),

        CONSTRAINT CK_Fact_Sales_DiscountPercent
            CHECK (DiscountPercent BETWEEN 0 AND 100),

        CONSTRAINT CK_Fact_Sales_NonNegativeAmounts
            CHECK
            (
                GrossSales >= 0
                AND DiscountAmount >= 0
                AND NetSales >= 0
            )
    );
END;
GO

/* Helpful FK lookup indexes; safe to re-run */
IF NOT EXISTS
(
    SELECT 1 FROM sys.indexes
    WHERE object_id = OBJECT_ID(N'dw.Fact_Sales')
      AND name = N'IX_Fact_Sales_CustomerKey'
)
    CREATE INDEX IX_Fact_Sales_CustomerKey ON dw.Fact_Sales(CustomerKey);
GO

IF NOT EXISTS
(
    SELECT 1 FROM sys.indexes
    WHERE object_id = OBJECT_ID(N'dw.Fact_Sales')
      AND name = N'IX_Fact_Sales_ProductKey'
)
    CREATE INDEX IX_Fact_Sales_ProductKey ON dw.Fact_Sales(ProductKey);
GO

IF NOT EXISTS
(
    SELECT 1 FROM sys.indexes
    WHERE object_id = OBJECT_ID(N'dw.Fact_Sales')
      AND name = N'IX_Fact_Sales_DateKey'
)
    CREATE INDEX IX_Fact_Sales_DateKey ON dw.Fact_Sales(DateKey);
GO

/* ============================
   5. Verification
   ============================ */
SELECT
    s.name AS SchemaName,
    t.name AS TableName,
    SUM(p.rows) AS TotalRows
FROM sys.tables AS t
INNER JOIN sys.schemas AS s
    ON s.schema_id = t.schema_id
LEFT JOIN sys.partitions AS p
    ON p.object_id = t.object_id
   AND p.index_id IN (0, 1)
WHERE s.name = N'dw'
  AND t.name IN
  (
      N'Dim_Customer',
      N'Dim_Product',
      N'Dim_Date',
      N'Fact_Sales'
  )
GROUP BY s.name, t.name
ORDER BY t.name;
GO

SELECT N'Dim_Customer' AS DimensionName, CustomerKey AS UnknownKey
FROM dw.Dim_Customer WHERE CustomerKey = 0
UNION ALL
SELECT N'Dim_Product', ProductKey
FROM dw.Dim_Product WHERE ProductKey = 0
UNION ALL
SELECT N'Dim_Date', DateKey
FROM dw.Dim_Date WHERE DateKey = 0;
GO
