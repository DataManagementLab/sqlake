# Query #1

## Idealistic Query

```sql
SELECT country_name,
       RANK() OVER (PARTITION BY country_name ORDER BY annual_patronage DESC, airport_name) AS patronage_rank, airport_name,
       iata_code,
       annual_patronage
FROM airport_hubs
WHERE NOT airport_name IS NULL
  AND NOT country_name IS NULL
  AND NOT annual_patronage IS NULL
ORDER BY country_name,
         patronage_rank LIMIT 100
```

## Executable Golden Query

```sql
WITH all_hubs AS (SELECT AirportName                            AS airport_name,
                         IataCode                               AS iata_code,
                         Country                                AS country_name,
                         CAST(AnnualPassengerTraffic AS BIGINT) AS annual_patronage
                  FROM SkyTeamAirportHubs
                  WHERE NOT AirportName IS NULL
                    AND NOT Country IS NULL
                    AND NOT AnnualPassengerTraffic IS NULL
                  UNION ALL
                  SELECT airport_name,
                         iata_code,
                         country                          AS country_name,
                         CAST(annual_patronage AS BIGINT) AS annual_patronage
                  FROM airport_information
                  WHERE NOT airport_name IS NULL
                    AND NOT country IS NULL
                    AND NOT annual_patronage IS NULL
                  UNION ALL
                  SELECT AirportName                     AS airport_name,
                         IataCode                        AS iata_code,
                         CountryName                     AS country_name,
                         CAST(AnnualPatronage AS BIGINT) AS annual_patronage
                  FROM AirportDetails
                  WHERE NOT AirportName IS NULL
                    AND NOT CountryName IS NULL
                    AND NOT AnnualPatronage IS NULL
                  UNION ALL
                  SELECT airport_name,
                         iata_code,
                         country                          AS country_name,
                         CAST(annual_patronage AS BIGINT) AS annual_patronage
                  FROM oneworld_airport_details
                  WHERE NOT airport_name IS NULL
                    AND NOT country IS NULL
                    AND NOT annual_patronage IS NULL
                  UNION ALL
                  SELECT Airport_Name                     AS airport_name,
                         Iata_Code                        AS iata_code,
                         Country_Name                     AS country_name,
                         CAST(Annual_Patronage AS BIGINT) AS annual_patronage
                  FROM Cargo_Airline_Airport_Details
                  WHERE NOT Airport_Name IS NULL
                    AND NOT Country_Name IS NULL
                    AND NOT Annual_Patronage IS NULL
                  UNION ALL
                  SELECT AirportName                     AS airport_name,
                         IataCode                        AS iata_code,
                         Country                         AS country_name,
                         CAST(AnnualPatronage AS BIGINT) AS annual_patronage
                  FROM AirportInformation
                  WHERE NOT AirportName IS NULL
                    AND NOT Country IS NULL
                    AND NOT AnnualPatronage IS NULL
                  UNION ALL
                  SELECT AirportName                     AS airport_name,
                         IataCode                        AS iata_code,
                         Country                         AS country_name,
                         CAST(AnnualPatronage AS BIGINT) AS annual_patronage
                  FROM AirportScheduledDestinations
                  WHERE NOT AirportName IS NULL
                    AND NOT Country IS NULL
                    AND NOT AnnualPatronage IS NULL
                  UNION ALL
                  SELECT AirportName                            AS airport_name,
                         IataCode                               AS iata_code,
                         Country                                AS country_name,
                         CAST(AnnualPassengerTraffic AS BIGINT) AS annual_patronage
                  FROM ScheduledServiceDestinations
                  WHERE NOT AirportName IS NULL
                    AND NOT Country IS NULL
                    AND NOT AnnualPassengerTraffic IS NULL
                  UNION ALL
                  SELECT AirportName                     AS airport_name,
                         IataCode                        AS iata_code,
                         Country                         AS country_name,
                         CAST(AnnualPatronage AS BIGINT) AS annual_patronage
                  FROM ScheduledServiceDestination
                  WHERE NOT AirportName IS NULL
                    AND NOT Country IS NULL
                    AND NOT AnnualPatronage IS NULL
                  UNION ALL
                  SELECT AIRPORT_NAME                     AS airport_name,
                         IATA_CODE                        AS iata_code,
                         COUNTRY                          AS country_name,
                         CAST(ANNUAL_PATRONAGE AS BIGINT) AS annual_patronage
                  FROM AIRPORT_SCHEDULED_DESTINATIONS
                  WHERE NOT AIRPORT_NAME IS NULL
                    AND NOT COUNTRY IS NULL
                    AND NOT ANNUAL_PATRONAGE IS NULL
                  UNION ALL
                  SELECT AIRPORT_NAME                     AS airport_name,
                         IATA_CODE                        AS iata_code,
                         COUNTRY                          AS country_name,
                         CAST(ANNUAL_PATRONAGE AS BIGINT) AS annual_patronage
                  FROM AIRPORT_SERVICE_DESTINATIONS
                  WHERE NOT AIRPORT_NAME IS NULL
                    AND NOT COUNTRY IS NULL
                    AND NOT ANNUAL_PATRONAGE IS NULL
                  UNION ALL
                  SELECT AIRPORT_NAME                     AS airport_name,
                         IATA_CODE                        AS iata_code,
                         COUNTRY                          AS country_name,
                         CAST(ANNUAL_PATRONAGE AS BIGINT) AS annual_patronage
                  FROM AIRPORT_SERVICE_DESTINATIONS_01
                  WHERE NOT AIRPORT_NAME IS NULL
                    AND NOT COUNTRY IS NULL
                    AND NOT ANNUAL_PATRONAGE IS NULL),
     deduped_hubs AS (SELECT airport_name,
                             iata_code,
                             country_name,
                             annual_patronage
                      FROM (SELECT *,
                                   ROW_NUMBER() OVER (
        PARTITION BY COALESCE(iata_code, airport_name || '|' || country_name)
        ORDER BY annual_patronage DESC, airport_name
      ) AS dedupe_rank
                            FROM all_hubs) AS s
                      WHERE dedupe_rank = 1),
     ranked_hubs AS (SELECT country_name,
                            airport_name,
                            iata_code,
                            annual_patronage,
                            RANK() OVER (PARTITION BY country_name ORDER BY annual_patronage DESC, airport_name) AS patronage_rank
                     FROM deduped_hubs)
SELECT country_name,
       patronage_rank,
       airport_name,
       iata_code,
       annual_patronage
FROM ranked_hubs
ORDER BY country_name,
         patronage_rank LIMIT 100
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`, `noisy_data`

## Difficulty

`hard`

# Query #2

## Idealistic Query

```sql
SELECT country,
       SUM(CASE WHEN organization_type = 'regulator' THEN 1 ELSE 0 END)      AS regulator_count,
       SUM(CASE WHEN organization_type = 'standards body' THEN 1 ELSE 0 END) AS standards_body_count
FROM organizations
WHERE NOT country IS NULL
GROUP BY country
HAVING SUM(CASE WHEN organization_type = 'regulator' THEN 1 ELSE 0 END) >= 1
   AND SUM(CASE WHEN organization_type = 'standards body' THEN 1 ELSE 0 END) >= 1
ORDER BY country
```

## Executable Golden Query

```sql
WITH regulator_counts AS (SELECT country,
                                 COUNT(DISTINCT authority_name) AS regulator_count
                          FROM (SELECT COUNTRY_OF_OPERATION AS country,
                                       AUTHORITY_NAME       AS authority_name
                                FROM REGULATORY_AUTHORITIES
                                WHERE NOT COUNTRY_OF_OPERATION IS NULL
                                  AND NOT AUTHORITY_NAME IS NULL
                                UNION ALL
                                SELECT CountryOfOperation AS country,
                                       AuthorityName      AS authority_name
                                FROM RailwayAuthority
                                WHERE NOT CountryOfOperation IS NULL
                                  AND NOT AuthorityName IS NULL) AS regulators
                          GROUP BY country),
     standards_body_counts AS (SELECT Country_Of_Origin           AS country,
                                      COUNT(DISTINCT Agency_Name) AS standards_body_count
                               FROM International_Standards_Agencies
                               WHERE NOT Country_Of_Origin IS NULL
                                 AND NOT Agency_Name IS NULL
                               GROUP BY Country_Of_Origin)
SELECT regulator_counts.country                   AS country,
       regulator_counts.regulator_count           AS regulator_count,
       standards_body_counts.standards_body_count AS standards_body_count
FROM regulator_counts
         JOIN standards_body_counts
              ON regulator_counts.country = standards_body_counts.country
ORDER BY country
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`, `incorrect_filter_condition`

## Difficulty

`easy`

# Query #3

## Idealistic Query

```sql
SELECT country,
       service_status,
       COUNT(DISTINCT destination_id) AS destination_count
FROM services
WHERE is_scheduled = TRUE
  AND NOT country IS NULL
  AND NOT service_status IS NULL
GROUP BY country,
         service_status
ORDER BY country,
         service_status
```

## Executable Golden Query

```sql
WITH unified_destinations AS (SELECT AirportName        AS airport_name,
                                     Country            AS country,
                                     DestinationAirport AS scheduled_destination,
                                     OperationalStatus  AS operational_status
                              FROM ScheduledServiceDestination
                              UNION ALL
                              SELECT AirportName          AS airport_name,
                                     Country              AS country,
                                     ScheduledDestination AS scheduled_destination,
                                     OperationalStatus    AS operational_status
                              FROM ScheduledServiceDestinations
                              UNION ALL
                              SELECT AIRPORT_NAME          AS airport_name,
                                     COUNTRY               AS country,
                                     SCHEDULED_DESTINATION AS scheduled_destination,
                                     OPERATIONAL_STATUS    AS operational_status
                              FROM AIRPORT_SERVICE_DESTINATIONS
                              UNION ALL
                              SELECT AIRPORT_NAME          AS airport_name,
                                     COUNTRY               AS country,
                                     SCHEDULED_DESTINATION AS scheduled_destination,
                                     OPERATIONAL_STATUS    AS operational_status
                              FROM AIRPORT_SCHEDULED_DESTINATIONS
                              UNION ALL
                              SELECT AirportName          AS airport_name,
                                     Country              AS country,
                                     ScheduledDestination AS scheduled_destination,
                                     OperationalStatus    AS operational_status
                              FROM AirportScheduledDestinations
                              UNION ALL
                              SELECT AIRPORT_NAME AS airport_name,
                                     COUNTRY      AS country,
                                     DESTINATION  AS scheduled_destination,
                                     USAGE_STATUS AS operational_status
                              FROM AIRPORT_SERVICE_DESTINATIONS_01),
     unique_destinations AS (SELECT DISTINCT country,
                                             scheduled_destination,
                                             CASE
                                                 WHEN LOWER(operational_status) = 'in use' THEN 'active'
                                                 ELSE 'inactive' END AS service_status
                             FROM unified_destinations
                             WHERE NOT country IS NULL
                               AND NOT scheduled_destination IS NULL
                               AND NOT operational_status IS NULL)
SELECT country,
       service_status,
       COUNT(*) AS destination_count
FROM unique_destinations
GROUP BY country,
         service_status
ORDER BY country,
         service_status
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`, `missing_computation`, `noisy_data`

## Difficulty

`medium`

# Query #4

## Idealistic Query

```sql
SELECT asset_group,
       asset_name,
       asset_description,
       asset_type,
       country,
       place_name,
       organization_name,
       start_date
FROM maritime_assets
WHERE asset_group IN ('registered_ship', 'home_port', 'vessel_class')
  AND NOT asset_name IS NULL
  AND NOT country IS NULL
ORDER BY asset_group,
         asset_name LIMIT 100
```

## Executable Golden Query

```sql
WITH ship_assets_raw AS (SELECT 'registered_ship' AS asset_group,
                                ShipName          AS asset_name,
                                ShipDescription   AS asset_description,
                                ShipType          AS asset_type,
                                CountryOfRegistry AS country,
                                PortOfRegistry    AS place_name,
                                ShipManufacturer  AS organization_name,
                                ServiceEntryDate  AS start_date
                         FROM RegisteredShips_01
                         UNION ALL
                         SELECT 'registered_ship',
                                ship_name,
                                ship_description,
                                ship_type,
                                country_of_registry,
                                port_of_registry,
                                shipbuilder,
                                service_entry_date
                         FROM registered_ships_01
                         UNION ALL
                         SELECT 'registered_ship',
                                Ship_Name,
                                Ship_Description,
                                Ship_Type,
                                Country_Of_Registry,
                                Port_Of_Registry,
                                Shipbuilder,
                                Service_Entry_Date
                         FROM Registered_Ships
                         UNION ALL
                         SELECT 'registered_ship',
                                ShipName,
                                ShipDescription,
                                ShipType,
                                CountryOfRegistry,
                                PortOfRegistry,
                                ShipManufacturer,
                                ServiceEntryDate
                         FROM RegisteredShips_02
                         UNION ALL
                         SELECT 'registered_ship',
                                Ship_Name,
                                Ship_Description,
                                Ship_Type,
                                Country_Of_Registry,
                                Port_Of_Registry,
                                Shipbuilder,
                                Service_Entry_Date
                         FROM Registered_Ships_Details
                         UNION ALL
                         SELECT 'registered_ship',
                                ShipName,
                                ShipDescription,
                                ShipType,
                                CountryOfRegistry,
                                PortOfRegistry,
                                ShipManufacturer,
                                ServiceEntryDate
                         FROM RegisteredShips
                         UNION ALL
                         SELECT 'registered_ship',
                                SHIP_NAME,
                                SHIP_DESCRIPTION,
                                SHIP_TYPE,
                                COUNTRY_OF_REGISTRY,
                                PORT_OF_REGISTRY,
                                SHIP_MANUFACTURER,
                                SERVICE_ENTRY_DATE
                         FROM REGISTERED_SHIPS_DETAILS_01),
     ship_assets AS (SELECT asset_group,
                            asset_name,
                            MIN(asset_description) AS asset_description,
                            MIN(asset_type)        AS asset_type,
                            country,
                            MIN(place_name)        AS place_name,
                            MIN(organization_name) AS organization_name,
                            MIN(start_date)        AS start_date
                     FROM ship_assets_raw
                     WHERE NOT asset_name IS NULL
                       AND NOT country IS NULL
                     GROUP BY asset_group,
                              asset_name,
                              country),
     port_assets_raw AS (SELECT 'home_port'          AS asset_group,
                                PortName             AS asset_name,
                                PortDescription      AS asset_description,
                                PortType             AS asset_type,
                                Country              AS country,
                                AdministrativeEntity AS place_name,
                                CAST(NULL AS TEXT)   AS organization_name,
                                CAST(NULL AS TEXT)   AS start_date
                         FROM SwedishHeritageShipHomePorts
                         UNION ALL
                         SELECT 'home_port',
                                PORT_NAME,
                                PORT_DESCRIPTION,
                                COALESCE(PORT_CATEGORY, INSTANCE_TYPE),
                                COUNTRY,
                                ADMINISTRATIVE_ENTITY,
                                CAST(NULL AS TEXT),
                                CAST(NULL AS TEXT)
                         FROM LIFEBOAT_HOME_PORT_REGISTRY),
     port_assets AS (SELECT asset_group,
                            asset_name,
                            MIN(asset_description) AS asset_description,
                            MIN(asset_type)        AS asset_type,
                            country,
                            MIN(place_name)        AS place_name,
                            CAST(NULL AS TEXT)     AS organization_name,
                            CAST(NULL AS TEXT)     AS start_date
                     FROM port_assets_raw
                     WHERE NOT asset_name IS NULL
                       AND NOT country IS NULL
                     GROUP BY asset_group,
                              asset_name,
                              country),
     class_assets_raw AS (SELECT 'vessel_class'     AS asset_group,
                                 ClassName          AS asset_name,
                                 ClassDescription   AS asset_description,
                                 VesselType         AS asset_type,
                                 OriginCountry      AS country,
                                 CAST(NULL AS TEXT) AS place_name,
                                 OperatingNavy      AS organization_name,
                                 ServiceEntryDate   AS start_date
                          FROM NavalVesselClasses_02
                          UNION ALL
                          SELECT 'vessel_class',
                                 VesselClassName,
                                 VesselClassDescription,
                                 COALESCE(VesselSubclass, VesselType),
                                 OriginCountry,
                                 CAST(NULL AS TEXT),
                                 OperatingNavy,
                                 ServiceEntryDate
                          FROM NavalVesselClasses
                          UNION ALL
                          SELECT 'vessel_class',
                                 class_name,
                                 class_description,
                                 COALESCE(subclass_type, classification_type),
                                 origin_country,
                                 CAST(NULL AS TEXT),
                                 operating_navy,
                                 service_entry_date
                          FROM naval_vessel_classes_01
                          UNION ALL
                          SELECT 'vessel_class',
                                 VesselClassName,
                                 VesselDescription,
                                 COALESCE(VesselSubclass, VesselType),
                                 CountryOfOrigin,
                                 CAST(NULL AS TEXT),
                                 OperatingNavy,
                                 CAST(NULL AS TEXT)
                          FROM NavalVesselClasses_01
                          UNION ALL
                          SELECT 'vessel_class',
                                 VESSEL_CLASS_NAME,
                                 VESSEL_DESCRIPTION,
                                 COALESCE(VESSEL_SUBCLASS, VESSEL_TYPE),
                                 ORIGIN_COUNTRY,
                                 CAST(NULL AS TEXT),
                                 OPERATING_NAVY,
                                 CAST(NULL AS TEXT)
                          FROM NAVAL_VESSEL_CLASSES),
     class_assets AS (SELECT asset_group,
                             asset_name,
                             MIN(asset_description) AS asset_description,
                             MIN(asset_type)        AS asset_type,
                             country,
                             CAST(NULL AS TEXT)     AS place_name,
                             MIN(organization_name) AS organization_name,
                             MIN(start_date)        AS start_date
                      FROM class_assets_raw
                      WHERE NOT asset_name IS NULL
                        AND NOT country IS NULL
                      GROUP BY asset_group,
                               asset_name,
                               country)
SELECT asset_group,
       asset_name,
       asset_description,
       asset_type,
       country,
       place_name,
       organization_name,
       start_date
FROM (SELECT *
      FROM ship_assets
      UNION ALL
      SELECT *
      FROM port_assets
      UNION ALL
      SELECT *
      FROM class_assets) AS combined_assets
ORDER BY asset_group,
         asset_name LIMIT 100
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`, `missing_computation`

## Difficulty

`hard`

# Query #5

## Idealistic Query

```sql
SELECT organization_name,
       SUM(CASE WHEN listing_type = 'airline' THEN 1 ELSE 0 END)  AS airline_listings,
       SUM(CASE WHEN listing_type = 'operator' THEN 1 ELSE 0 END) AS operator_listings
FROM organization_listings
WHERE NOT organization_name IS NULL
GROUP BY organization_name
HAVING SUM(CASE WHEN listing_type = 'airline' THEN 1 ELSE 0 END) > 0
   AND SUM(CASE WHEN listing_type = 'operator' THEN 1 ELSE 0 END) > 0
ORDER BY organization_name
```

## Executable Golden Query

```sql
WITH airline_entities AS (SELECT LOWER(AirlineName) AS org_key,
                                 AirlineName        AS org_name,
                                 'fleet_ops'        AS src
                          FROM AirlineFleetAndOperations
                          WHERE NOT AirlineName IS NULL
                            AND NOT EntityType IS NULL
                            AND LOWER(EntityType) LIKE '%airline%'
                          UNION ALL
                          SELECT LOWER(Airline_Name) AS org_key,
                                 Airline_Name        AS org_name,
                                 'operators'         AS src
                          FROM Airline_Operators
                          WHERE NOT Airline_Name IS NULL
                            AND NOT Entity_Type IS NULL
                            AND LOWER(Entity_Type) LIKE '%airline%'
                          UNION ALL
                          SELECT LOWER(AirlineName) AS org_key,
                                 AirlineName        AS org_name,
                                 'a300_ops'         AS src
                          FROM AirlinesOperatingAirbusA300
                          WHERE NOT AirlineName IS NULL
                            AND NOT EntityType IS NULL
                            AND LOWER(EntityType) LIKE '%airline%'
                          UNION ALL
                          SELECT LOWER(Airline_Name) AS org_key,
                                 Airline_Name        AS org_name,
                                 'ops_01'            AS src
                          FROM Airline_Operations_01
                          WHERE NOT Airline_Name IS NULL
                            AND NOT Entity_Type IS NULL
                            AND LOWER(Entity_Type) LIKE '%airline%'
                          UNION ALL
                          SELECT LOWER(AirlineName) AS org_key,
                                 AirlineName        AS org_name,
                                 'history'          AS src
                          FROM AirlineOperationsAndHistory
                          WHERE NOT AirlineName IS NULL
                            AND NOT EntityType IS NULL
                            AND LOWER(EntityType) LIKE '%airline%'
                          UNION ALL
                          SELECT LOWER(AIRLINE_NAME) AS org_key,
                                 AIRLINE_NAME        AS org_name,
                                 'ops_allcaps'       AS src
                          FROM AIRLINE_OPERATIONS
                          WHERE NOT AIRLINE_NAME IS NULL
                            AND NOT ENTITY_TYPE IS NULL
                            AND LOWER(ENTITY_TYPE) LIKE '%airline%'
                          UNION ALL
                          SELECT LOWER(AirlineName) AS org_key,
                                 AirlineName        AS org_name,
                                 'ops'              AS src
                          FROM AirlineOperations
                          WHERE NOT AirlineName IS NULL
                            AND NOT EntityType IS NULL
                            AND LOWER(EntityType) LIKE '%airline%'
                          UNION ALL
                          SELECT LOWER(AirlineName) AS org_key,
                                 AirlineName        AS org_name,
                                 'skyteam_member'   AS src
                          FROM SkyTeamMemberAirlines
                          WHERE NOT AirlineName IS NULL
                            AND NOT EntityType IS NULL
                            AND LOWER(EntityType) LIKE '%airline%'
                          UNION ALL
                          SELECT LOWER(airline_name) AS org_key,
                                 airline_name        AS org_name,
                                 'oneworld_member'   AS src
                          FROM oneworld_member_airlines
                          WHERE NOT airline_name IS NULL
                            AND NOT entity_type IS NULL
                            AND LOWER(entity_type) LIKE '%airline%'),
     airline_agg AS (SELECT org_key,
                            MIN(org_name) AS organization_name,
                            COUNT(*)      AS airline_listings
                     FROM airline_entities
                     GROUP BY org_key),
     operator_entities AS (SELECT LOWER(OperatorName)  AS org_key,
                                  OperatorName         AS org_name,
                                  'transport_operator' AS src
                           FROM TransportOperator
                           WHERE NOT OperatorName IS NULL
                           UNION ALL
                           SELECT LOWER(OperatorName) AS org_key,
                                  OperatorName        AS org_name,
                                  'airport_operator'  AS src
                           FROM AirportOperator
                           WHERE NOT OperatorName IS NULL
                           UNION ALL
                           SELECT LOWER(AgencyName)  AS org_key,
                                  AgencyName         AS org_name,
                                  'transport_agency' AS src
                           FROM TransportationAgencyOperators
                           WHERE NOT AgencyName IS NULL
                           UNION ALL
                           SELECT LOWER(RailroadName) AS org_key,
                                  RailroadName        AS org_name,
                                  'railroad_operator' AS src
                           FROM RailroadOperators
                           WHERE NOT RailroadName IS NULL
                           UNION ALL
                           SELECT LOWER(Operating_Entity) AS org_key,
                                  Operating_Entity        AS org_name,
                                  'aircraft_operator'     AS src
                           FROM Aircraft_Operators
                           WHERE NOT Operating_Entity IS NULL),
     operator_agg AS (SELECT org_key,
                             COUNT(*) AS operator_listings
                      FROM operator_entities
                      GROUP BY org_key)
SELECT a.organization_name AS organization_name,
       a.airline_listings  AS airline_listings,
       o.operator_listings AS operator_listings
FROM airline_agg AS a
         JOIN operator_agg AS o
              ON a.org_key = o.org_key
ORDER BY organization_name
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`, `incorrect_filter_condition`, `noisy_data`

## Difficulty

`hard`

# Query #6

## Idealistic Query

```sql
SELECT time_zone,
       MAX(utc_offset_hours)                                           AS utc_offset_hours,
       SUM(CASE WHEN location_type = 'served place' THEN 1 ELSE 0 END) AS served_place_count,
       SUM(CASE WHEN location_type = 'home port' THEN 1 ELSE 0 END)    AS home_port_count,
       CASE
           WHEN SUM(CASE WHEN location_type = 'served place' THEN 1 ELSE 0 END) > 0
               AND SUM(CASE WHEN location_type = 'home port' THEN 1 ELSE 0 END) > 0
               THEN 'both'
           WHEN SUM(CASE WHEN location_type = 'served place' THEN 1 ELSE 0 END) > 0
               THEN 'served places only'
           ELSE 'home ports only'
           END                                                         AS coverage_group
FROM locations
WHERE location_type IN ('served place', 'home port')
  AND NOT time_zone IS NULL
GROUP BY time_zone
ORDER BY time_zone
```

## Executable Golden Query

```sql
WITH served_places_raw AS (SELECT municipality_name AS place_name,
                                  country_name      AS country_name,
                                  time_zone         AS time_zone
                           FROM municipalities_served_by_airports
                           UNION ALL
                           SELECT CITY_NAME AS place_name,
                                  COUNTRY   AS country_name,
                                  TIME_ZONE AS time_zone
                           FROM PLACE_SERVED_BY_TRANSPORT_HUB
                           UNION ALL
                           SELECT CITY_NAME    AS place_name,
                                  COUNTRY_NAME AS country_name,
                                  TIME_ZONE    AS time_zone
                           FROM PLACE_SERVED_BY_TRANSPORT_HUB_01
                           UNION ALL
                           SELECT CITY_NAME    AS place_name,
                                  COUNTRY_NAME AS country_name,
                                  TIME_ZONE    AS time_zone
                           FROM AIRPORT_SCHEDULED_SERVICE_DESTINATIONS
                           UNION ALL
                           SELECT CityName    AS place_name,
                                  CountryName AS country_name,
                                  TimeZone    AS time_zone
                           FROM AirportServedCities
                           UNION ALL
                           SELECT MunicipalityName AS place_name,
                                  CountryName      AS country_name,
                                  TimeZone         AS time_zone
                           FROM MunicipalitiesServedByAirports
                           UNION ALL
                           SELECT CityName    AS place_name,
                                  CountryName AS country_name,
                                  TimeZone    AS time_zone
                           FROM AirportServedCities_01),
     served_places AS (SELECT DISTINCT place_name,
                                       country_name,
                                       time_zone
                       FROM served_places_raw),
     home_ports_raw AS (SELECT PortName AS port_name,
                               Country  AS country_name,
                               TimeZone AS time_zone
                        FROM SwedishHeritageShipHomePorts
                        UNION ALL
                        SELECT PORT_NAME AS port_name,
                               COUNTRY   AS country_name,
                               TIME_ZONE AS time_zone
                        FROM LIFEBOAT_HOME_PORT_REGISTRY),
     home_ports AS (SELECT DISTINCT port_name,
                                    country_name,
                                    time_zone
                    FROM home_ports_raw),
     time_zone_lookup_raw AS (SELECT UtcOffsetLabel AS time_zone,
                                     UtcOffsetValue AS utc_offset_hours
                              FROM TimeZoneDetails
                              WHERE NOT UtcOffsetLabel IS NULL
                                AND NOT UtcOffsetValue IS NULL
                              UNION ALL
                              SELECT EquivalentTimeZone AS time_zone,
                                     UtcOffsetValue     AS utc_offset_hours
                              FROM TimeZoneDetails
                              WHERE NOT EquivalentTimeZone IS NULL
                                AND NOT UtcOffsetValue IS NULL
                              UNION ALL
                              SELECT Utc_Offset_Label AS time_zone,
                                     Utc_Offset_Value AS utc_offset_hours
                              FROM Time_Zone_Offsets
                              WHERE NOT Utc_Offset_Label IS NULL
                                AND NOT Utc_Offset_Value IS NULL
                              UNION ALL
                              SELECT Equivalent_Time_Zone AS time_zone,
                                     Utc_Offset_Value     AS utc_offset_hours
                              FROM Time_Zone_Offsets
                              WHERE NOT Equivalent_Time_Zone IS NULL
                                AND NOT Utc_Offset_Value IS NULL),
     time_zone_lookup AS (SELECT time_zone,
                                 MAX(utc_offset_hours) AS utc_offset_hours
                          FROM time_zone_lookup_raw
                          GROUP BY time_zone),
     served_counts AS (SELECT time_zone,
                              COUNT(*) AS served_place_count
                       FROM served_places
                       GROUP BY time_zone),
     home_port_counts AS (SELECT time_zone,
                                 COUNT(*) AS home_port_count
                          FROM home_ports
                          GROUP BY time_zone),
     all_time_zones AS (SELECT time_zone
                        FROM served_counts
                        UNION
                        SELECT time_zone
                        FROM home_port_counts)
SELECT a.time_zone                       AS time_zone,
       l.utc_offset_hours                AS utc_offset_hours,
       COALESCE(s.served_place_count, 0) AS served_place_count,
       COALESCE(h.home_port_count, 0)    AS home_port_count,
       CASE
           WHEN NOT s.time_zone IS NULL AND NOT h.time_zone IS NULL
               THEN 'both'
           WHEN NOT s.time_zone IS NULL
               THEN 'served places only'
           ELSE 'home ports only'
           END                           AS coverage_group
FROM all_time_zones AS a
         LEFT JOIN served_counts AS s
                   ON a.time_zone = s.time_zone
         LEFT JOIN home_port_counts AS h
                   ON a.time_zone = h.time_zone
         LEFT JOIN time_zone_lookup AS l
                   ON a.time_zone = l.time_zone
ORDER BY a.time_zone
```

## Challenge Tags

`misnaming`, `column_mismatch`, `horizontal_table_mismatch`, `vertical_table_mismatch`

## Difficulty

`hard`

# Query #7

## Idealistic Query

```sql
SELECT configuration_name,
       configuration_description,
       cylinder_count,
       image_file
FROM engine_configurations
WHERE NOT configuration_description IS NULL
  AND NOT cylinder_count IS NULL
  AND NOT image_file IS NULL
ORDER BY configuration_name
```

## Executable Golden Query

```sql
SELECT DISTINCT ENGINE_TYPE                 AS configuration_name,
                ENGINE_DESCRIPTION          AS configuration_description,
                CAST(CYLINDER_COUNT AS INT) AS cylinder_count,
                ENGINE_IMAGE                AS image_file
FROM AIRCRAFT_ENGINE_CONFIGURATIONS
WHERE NOT ENGINE_TYPE IS NULL
  AND NOT ENGINE_DESCRIPTION IS NULL
  AND NOT CYLINDER_COUNT IS NULL
  AND NOT ENGINE_IMAGE IS NULL
ORDER BY configuration_name
```

## Challenge Tags

`misnaming`, `noisy_data`

## Difficulty

`easy`

# Query #8

## Idealistic Query

```sql
SELECT country_name,
       territory_name,
       COUNT(DISTINCT railway_line_id) AS railway_line_count
FROM railway_line_territories
WHERE NOT territory_name IS NULL
GROUP BY country_name,
         territory_name
ORDER BY country_name ASC,
         territory_name ASC LIMIT 100
```

## Executable Golden Query

```sql
WITH all_lines AS (SELECT country               AS country,
                          administrative_entity AS administrative_territory,
                          line_name             AS line_name
                   FROM railway_lines_01
                   UNION ALL
                   SELECT Country              AS country,
                          AdministrativeEntity AS administrative_territory,
                          LineName             AS line_name
                   FROM RailwayLines
                   UNION ALL
                   SELECT Country              AS country,
                          AdministrativeEntity AS administrative_territory,
                          LineName             AS line_name
                   FROM JapaneseRailwayLines
                   UNION ALL
                   SELECT Country              AS country,
                          AdministrativeEntity AS administrative_territory,
                          LineName             AS line_name
                   FROM RailwayLine_01
                   UNION ALL
                   SELECT Country              AS country,
                          AdministrativeEntity AS administrative_territory,
                          LineName             AS line_name
                   FROM KeihanRailwayLines
                   UNION ALL
                   SELECT CountryOfOperation   AS country,
                          AdministrativeEntity AS administrative_territory,
                          LineName             AS line_name
                   FROM RailwayLine
                   UNION ALL
                   SELECT Country               AS country,
                          Administrative_Entity AS administrative_territory,
                          Line_Name             AS line_name
                   FROM Connects_With
                   UNION ALL
                   SELECT Country               AS country,
                          Administrative_Entity AS administrative_territory,
                          Route_Label           AS line_name
                   FROM S_Bahn_Route_Details
                   UNION ALL
                   SELECT Country              AS country,
                          AdministrativeEntity AS administrative_territory,
                          ServiceLabel         AS line_name
                   FROM SBahnServiceRoutes
                   UNION ALL
                   SELECT Country              AS country,
                          AdministrativeEntity AS administrative_territory,
                          ServiceLabel         AS line_name
                   FROM RerVaudServiceRoutes
                   UNION ALL
                   SELECT COUNTRY_OF_OPERATION AS country,
                          ADMINISTRATIVE_AREA  AS administrative_territory,
                          ROUTE_LABEL          AS line_name
                   FROM METRO_TRAM_ROUTE_DETAILS
                   UNION ALL
                   SELECT Country              AS country,
                          AdministrativeEntity AS administrative_territory,
                          ServiceName          AS line_name
                   FROM RailServiceRoutes),
     deduped_lines AS (SELECT DISTINCT country,
                                       administrative_territory,
                                       line_name
                       FROM all_lines
                       WHERE NOT country IS NULL
                         AND NOT administrative_territory IS NULL
                         AND NOT line_name IS NULL)
SELECT country                  AS country_name,
       administrative_territory AS territory_name,
       COUNT(*)                 AS railway_line_count
FROM deduped_lines
GROUP BY 1,
         2
ORDER BY country_name,
         territory_name LIMIT 100
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`

## Difficulty

`hard`

# Query #9

## Idealistic Query

```sql
SELECT iso_code,
       currency_name,
       symbol,
       issuing_authority,
       jurisdiction
FROM currencies
WHERE NOT iso_code IS NULL
  AND NOT currency_name IS NULL
  AND NOT symbol IS NULL
  AND NOT issuing_authority IS NULL
  AND NOT jurisdiction IS NULL
ORDER BY iso_code LIMIT 100
```

## Executable Golden Query

```sql
WITH all_currencies AS (SELECT CurrencyName                            AS currency_name,
                               IsoCode                                 AS currency_code,
                               COALESCE(UnitSymbol, CurrencySymbol)    AS currency_symbol,
                               CentralBank                             AS issuing_authority,
                               COALESCE(Jurisdiction, CountryOfOrigin) AS jurisdiction
                        FROM CurrencyDetails
                        UNION ALL
                        SELECT CURRENCY_NAME                              AS currency_name,
                               ISO4217CODE                                AS currency_code,
                               CURRENCY_SYMBOL                            AS currency_symbol,
                               CENTRAL_BANK_ISSUER                        AS issuing_authority,
                               COALESCE(APPLICABLE_JURISDICTION, COUNTRY) AS jurisdiction
                        FROM CURRENCY_DETAILS
                        UNION ALL
                        SELECT Currency_Name                                        AS currency_name,
                               Iso_Code                                             AS currency_code,
                               COALESCE(Unit_Symbol, Currency_Symbol)               AS currency_symbol,
                               Issuing_Authority                                    AS issuing_authority,
                               COALESCE(Applicable_Jurisdiction, Country_Of_Origin) AS jurisdiction
                        FROM Currency_Details_02
                        UNION ALL
                        SELECT Currency_Name                                   AS currency_name,
                               Iso_4217_Code                                   AS currency_code,
                               Currency_Symbol                                 AS currency_symbol,
                               Central_Bank_Issuer                             AS issuing_authority,
                               COALESCE(Applicable_Jurisdiction, Country_Name) AS jurisdiction
                        FROM Currency_Details_01),
     complete_currencies AS (SELECT *
                             FROM all_currencies
                             WHERE NOT currency_name IS NULL
                               AND NOT currency_code IS NULL
                               AND NOT currency_symbol IS NULL
                               AND NOT issuing_authority IS NULL
                               AND NOT jurisdiction IS NULL),
     reference_sheet AS (SELECT currency_code,
                                MIN(currency_name)     AS currency_name,
                                MIN(currency_symbol)   AS symbol,
                                MIN(issuing_authority) AS issuing_authority,
                                MIN(jurisdiction)      AS jurisdiction
                         FROM complete_currencies
                         GROUP BY currency_code)
SELECT currency_code AS iso_code,
       currency_name,
       symbol,
       issuing_authority,
       jurisdiction
FROM reference_sheet
ORDER BY iso_code LIMIT 100
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`, `missing_computation`

## Difficulty

`medium`

# Query #10

## Idealistic Query

```sql
SELECT transport_network,
       COUNT(*)                      AS line_count,
       ROUND(SUM(line_length_km), 1) AS total_line_length_km
FROM railway_lines
WHERE NOT transport_network IS NULL
  AND NOT line_length_km IS NULL
GROUP BY transport_network
ORDER BY transport_network
```

## Executable Golden Query

```sql
WITH unified_lines AS (SELECT LineName                     AS line_name,
                              Country                      AS country,
                              TransportNetwork             AS transport_network,
                              CAST(LineLengthKm AS DOUBLE) AS line_length_km
                       FROM JapaneseRailwayLines
                       UNION ALL
                       SELECT Line_Name                      AS line_name,
                              Country                        AS country,
                              Transport_Network              AS transport_network,
                              CAST(Line_Length_Km AS DOUBLE) AS line_length_km
                       FROM Connects_With
                       UNION ALL
                       SELECT Route_Label                     AS line_name,
                              Country                         AS country,
                              Transport_Network               AS transport_network,
                              CAST(Route_Length_Km AS DOUBLE) AS line_length_km
                       FROM S_Bahn_Route_Details
                       UNION ALL
                       SELECT ServiceName                   AS line_name,
                              Country                       AS country,
                              TransportNetwork              AS transport_network,
                              CAST(RouteLengthKm AS DOUBLE) AS line_length_km
                       FROM RailServiceRoutes
                       UNION ALL
                       SELECT RouteLabel                    AS line_name,
                              Country                       AS country,
                              TransportNetworkName          AS transport_network,
                              CAST(RouteLengthKm AS DOUBLE) AS line_length_km
                       FROM StadtbahnRouteDetails),
     deduped_lines AS (SELECT DISTINCT line_name,
                                       country,
                                       transport_network,
                                       line_length_km
                       FROM unified_lines
                       WHERE NOT transport_network IS NULL
                         AND NOT line_length_km IS NULL)
SELECT transport_network             AS transport_network,
       COUNT(*)                      AS line_count,
       ROUND(SUM(line_length_km), 1) AS total_line_length_km
FROM deduped_lines
GROUP BY transport_network
ORDER BY transport_network
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`, `noisy_data`

## Difficulty

`medium`

# Query #11

## Idealistic Query

```sql
SELECT stop_name,
       stop_id,
       transport_network,
       service_line,
       adjacent_stop
FROM train_stop_inventory
WHERE NOT stop_id IS NULL
  AND NOT service_line IS NULL
ORDER BY stop_name
```

## Executable Golden Query

```sql
SELECT DISTINCT stop_name,
                stop_id,
                transport_network,
                service_line,
                adjacent_stop
FROM (SELECT STATION_NAME      AS stop_name,
             ONESTOP_ID        AS stop_id,
             TRANSPORT_NETWORK AS transport_network,
             SERVICE_LINE      AS service_line,
             ADJACENT_STATION  AS adjacent_stop
      FROM CONNECTICUT_DOT_TRAIN_STATIONS
      UNION ALL
      SELECT Station_Name      AS stop_name,
             Onestop_Id        AS stop_id,
             Transport_Network AS transport_network,
             Connecting_Line   AS service_line,
             Adjacent_Station  AS adjacent_stop
      FROM Terminus
      UNION ALL
      SELECT STATION_NAME     AS stop_name,
             UIC_CODE         AS stop_id,
             RAILWAY_LINE     AS transport_network,
             RAILWAY_LINE     AS service_line,
             ADJACENT_STATION AS adjacent_stop
      FROM RAILWAY_STATIONS_MANAGED_BY_SISTEMI_TERRITORIALI) AS train_stop_inventory
WHERE NOT stop_id IS NULL
  AND NOT service_line IS NULL
ORDER BY stop_name
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`

## Difficulty

`easy`

# Query #12

## Idealistic Query

```sql
SELECT alliance,
       member_airline,
       country,
       reward_program
FROM airlines
WHERE NOT alliance IS NULL
  AND NOT country IS NULL
  AND NOT reward_program IS NULL
ORDER BY alliance,
         member_airline LIMIT 100
```

## Executable Golden Query

```sql
WITH alliance_members AS (SELECT AirlineName          AS airline_name,
                                 AllianceName         AS alliance_name,
                                 CountryOfOrigin      AS country_of_origin,
                                 FrequentFlyerProgram AS reward_program
                          FROM SkyTeamMemberAirlines
                          WHERE NOT AirlineName IS NULL
                            AND NOT AllianceName IS NULL
                            AND NOT CountryOfOrigin IS NULL
                            AND LOWER(EntityType) LIKE '%airline%'
                          UNION ALL
                          SELECT airline_name           AS airline_name,
                                 alliance_name          AS alliance_name,
                                 country_of_origin      AS country_of_origin,
                                 frequent_flyer_program AS reward_program
                          FROM oneworld_member_airlines
                          WHERE NOT airline_name IS NULL
                            AND NOT alliance_name IS NULL
                            AND NOT country_of_origin IS NULL
                            AND LOWER(entity_type) LIKE '%airline%'
                          UNION ALL
                          SELECT Airline_Name           AS airline_name,
                                 Alliance_Membership    AS alliance_name,
                                 Country_Of_Origin      AS country_of_origin,
                                 Frequent_Flyer_Program AS reward_program
                          FROM Airline_Operations_01
                          WHERE NOT Airline_Name IS NULL
                            AND NOT Alliance_Membership IS NULL
                            AND NOT Country_Of_Origin IS NULL
                            AND LOWER(Entity_Type) LIKE '%airline%'
                          UNION ALL
                          SELECT AIRLINE_NAME        AS airline_name,
                                 ALLIANCE_MEMBERSHIP AS alliance_name,
                                 COUNTRY_OF_ORIGIN   AS country_of_origin,
                                 LOYALTY_PROGRAM     AS reward_program
                          FROM AIRLINE_OPERATIONS
                          WHERE NOT AIRLINE_NAME IS NULL
                            AND NOT ALLIANCE_MEMBERSHIP IS NULL
                            AND NOT COUNTRY_OF_ORIGIN IS NULL
                            AND LOWER(ENTITY_TYPE) LIKE '%airline%'
                          UNION ALL
                          SELECT AirlineName        AS airline_name,
                                 AllianceMembership AS alliance_name,
                                 CountryOfOrigin    AS country_of_origin,
                                 LoyaltyProgram     AS reward_program
                          FROM AirlineOperations
                          WHERE NOT AirlineName IS NULL
                            AND NOT AllianceMembership IS NULL
                            AND NOT CountryOfOrigin IS NULL
                            AND LOWER(EntityType) LIKE '%airline%'),
     reward_programs AS (SELECT Program_Name     AS program_name,
                                Airline_Operator AS airline_name
                         FROM Frequent_Flyer_Programs_01
                         WHERE Program_Type = 'frequent-flyer program'
                         UNION ALL
                         SELECT ProgramName      AS program_name,
                                OperatingAirline AS airline_name
                         FROM FrequentFlyerPrograms
                         WHERE ProgramType = 'frequent-flyer program'
                         UNION ALL
                         SELECT ProgramName     AS program_name,
                                AirlineOperator AS airline_name
                         FROM FrequentFlyerPrograms_01
                         WHERE ProgramType = 'frequent-flyer program'
                         UNION ALL
                         SELECT program_name      AS program_name,
                                operating_airline AS airline_name
                         FROM frequent_flyer_programs
                         WHERE program_type = 'frequent-flyer program'),
     reward_by_airline AS (SELECT airline_name,
                                  MIN(program_name) AS reward_program
                           FROM reward_programs
                           WHERE NOT airline_name IS NULL
                             AND NOT program_name IS NULL
                           GROUP BY airline_name)
SELECT am.alliance_name     AS alliance,
       am.airline_name      AS member_airline,
       am.country_of_origin AS country,
       COALESCE(
               MIN(am.reward_program) FILTER(WHERE
      NOT am.reward_program IS NULL),
               MIN(rba.reward_program)
       )                    AS reward_program
FROM alliance_members AS am
         LEFT JOIN reward_by_airline AS rba
                   ON am.airline_name = rba.airline_name
GROUP BY am.alliance_name,
         am.airline_name,
         am.country_of_origin
HAVING NOT COALESCE(
        MIN(am.reward_program) FILTER(WHERE
      NOT am.reward_program IS NULL),
        MIN(rba.reward_program)
           ) IS NULL
ORDER BY alliance,
         member_airline LIMIT 100
```

## Challenge Tags

`misnaming`, `horizontal_table_mismatch`, `vertical_table_mismatch`, `missing_computation`, `noisy_data`

## Difficulty

`hard`

# Query #13

## Idealistic Query

```sql
SELECT ROW_NUMBER() OVER (ORDER BY employee_count DESC, founding_year ASC) AS manufacturer_rank, manufacturer_name,
       employee_count,
       founding_year
FROM manufacturers
WHERE NOT employee_count IS NULL
  AND NOT founding_year IS NULL
ORDER BY manufacturer_rank
```

## Executable Golden Query

```sql
WITH unified_manufacturers AS (SELECT ManufacturerName  AS manufacturer_name,
                                      NumberOfEmployees AS employee_count,
                                      FoundingDate      AS founding_date
                               FROM TransportationManufacturers),
     ranked_manufacturers AS (SELECT DISTINCT manufacturer_name,
                                              CAST(employee_count AS BIGINT)                                  AS employee_count,
                                              TRY_CAST(REGEXP_EXTRACT(founding_date, '([0-9]{4})', 1) AS INT) AS founding_year,
                                              ROW_NUMBER()                                                       OVER (
      ORDER BY CAST(employee_count AS BIGINT) DESC, TRY_CAST(REGEXP_EXTRACT(founding_date, '([0-9]{4})', 1) AS INT) ASC, manufacturer_name ASC
    ) AS manufacturer_rank
                              FROM unified_manufacturers
                              WHERE NOT employee_count IS NULL
                                AND NOT founding_date IS NULL
                                AND NOT TRY_CAST(REGEXP_EXTRACT(founding_date, '([0-9]{4})', 1) AS INT) IS NULL)
SELECT manufacturer_rank,
       manufacturer_name,
       employee_count,
       founding_year
FROM ranked_manufacturers
ORDER BY manufacturer_rank
```

## Challenge Tags

`misnaming`, `missing_computation`, `noisy_data`

## Difficulty

`easy`

# Query #14

## Idealistic Query

```sql
SELECT terminus_name,
       adjacent_station_name,
       connecting_service,
       platform_count
FROM termini
WHERE NOT adjacent_station_name IS NULL
  AND NOT connecting_service IS NULL
  AND NOT platform_count IS NULL
ORDER BY terminus_name
```

## Executable Golden Query

```sql
WITH all_termini AS (SELECT *
                     FROM Terminus)
SELECT DISTINCT "Station_Name"                      AS terminus_name,
                "Adjacent_Station"                  AS adjacent_station_name,
                "Connecting_Service"                AS connecting_service,
                CAST("Platform_Track_Count" AS INT) AS platform_count
FROM all_termini
WHERE NOT "Station_Name" IS NULL
  AND NOT "Adjacent_Station" IS NULL
  AND NOT "Connecting_Service" IS NULL
  AND NOT "Platform_Track_Count" IS NULL
ORDER BY terminus_name
```

## Challenge Tags

`misnaming`, `noisy_data`

## Difficulty

`easy`

# Query #15

## Idealistic Query

```sql
SELECT s.manufacturer_name,
       COUNT(DISTINCT s.ship_name)  AS ship_record_count,
       COUNT(DISTINCT v.class_name) AS vessel_class_count
FROM ship_records AS s
         JOIN vessel_classes AS v
              ON s.manufacturer_name = v.manufacturer_name
WHERE NOT s.manufacturer_name IS NULL
  AND NOT s.ship_name IS NULL
  AND NOT v.class_name IS NULL
GROUP BY s.manufacturer_name
ORDER BY s.manufacturer_name
```

## Executable Golden Query

```sql
WITH ship_records AS (SELECT ShipManufacturer AS manufacturer_name,
                             ShipName         AS ship_name,
                             ImoNumber        AS imo_number
                      FROM RegisteredShips_01
                      UNION ALL
                      SELECT shipbuilder AS manufacturer_name,
                             ship_name   AS ship_name,
                             imo_number  AS imo_number
                      FROM registered_ships_01
                      UNION ALL
                      SELECT Shipbuilder AS manufacturer_name,
                             Ship_Name   AS ship_name,
                             Imo_Number  AS imo_number
                      FROM Registered_Ships
                      UNION ALL
                      SELECT ShipManufacturer AS manufacturer_name,
                             ShipName         AS ship_name,
                             ImoNumber        AS imo_number
                      FROM RegisteredShips_02
                      UNION ALL
                      SELECT Shipbuilder AS manufacturer_name,
                             Ship_Name   AS ship_name,
                             Imo_Number  AS imo_number
                      FROM Registered_Ships_Details
                      UNION ALL
                      SELECT ShipManufacturer AS manufacturer_name,
                             ShipName         AS ship_name,
                             ImoNumber        AS imo_number
                      FROM RegisteredShips
                      UNION ALL
                      SELECT SHIP_MANUFACTURER AS manufacturer_name,
                             SHIP_NAME         AS ship_name,
                             IMO_NUMBER        AS imo_number
                      FROM REGISTERED_SHIPS_DETAILS_01),
     ship_manufacturers AS (SELECT manufacturer_name,
                                   COUNT(DISTINCT ship_name) AS ship_record_count
                            FROM ship_records
                            WHERE NOT manufacturer_name IS NULL
                              AND NOT ship_name IS NULL
                            GROUP BY manufacturer_name),
     vessel_classes AS (SELECT Shipyard  AS manufacturer_name,
                               ClassName AS class_name
                        FROM NavalVesselClasses_02
                        UNION ALL
                        SELECT VesselManufacturer AS manufacturer_name,
                               VesselClassName    AS class_name
                        FROM NavalVesselClasses
                        UNION ALL
                        SELECT shipbuilder AS manufacturer_name,
                               class_name  AS class_name
                        FROM naval_vessel_classes_01
                        UNION ALL
                        SELECT VesselManufacturer AS manufacturer_name,
                               VesselClassName    AS class_name
                        FROM NavalVesselClasses_01
                        UNION ALL
                        SELECT VESSEL_MANUFACTURER AS manufacturer_name,
                               VESSEL_CLASS_NAME   AS class_name
                        FROM NAVAL_VESSEL_CLASSES),
     class_manufacturers AS (SELECT manufacturer_name,
                                    COUNT(DISTINCT class_name) AS vessel_class_count
                             FROM vessel_classes
                             WHERE NOT manufacturer_name IS NULL
                               AND NOT class_name IS NULL
                             GROUP BY manufacturer_name)
SELECT s.manufacturer_name  AS manufacturer_name,
       s.ship_record_count  AS ship_record_count,
       c.vessel_class_count AS vessel_class_count
FROM ship_manufacturers AS s
         INNER JOIN class_manufacturers AS c
                    ON s.manufacturer_name = c.manufacturer_name
ORDER BY manufacturer_name
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`

## Difficulty

`hard`

# Query #16

## Idealistic Query

```sql
SELECT DISTINCT hub_name,
                hub_iata_code,
                country_name,
                runway_designation,
                elevation_meters
FROM airport_hubs
WHERE NOT runway_designation IS NULL
  AND NOT elevation_meters IS NULL
ORDER BY elevation_meters DESC,
         hub_name
```

## Executable Golden Query

```sql
WITH all_hubs AS (SELECT AirportName     AS airport_name,
                         IataCode        AS iata_code,
                         IcaoCode        AS icao_code,
                         Country         AS country_name,
                         RunwayInfo      AS runway_designation,
                         ElevationMeters AS elevation_meters
                  FROM SkyTeamAirportHubs
                  UNION ALL
                  SELECT airport_name          AS airport_name,
                         iata_code             AS iata_code,
                         icao_code             AS icao_code,
                         country               AS country_name,
                         runway_identification AS runway_designation,
                         elevation_meters      AS elevation_meters
                  FROM airport_information
                  UNION ALL
                  SELECT AirportName       AS airport_name,
                         IataCode          AS iata_code,
                         IcaoCode          AS icao_code,
                         CountryName       AS country_name,
                         RunwayDesignation AS runway_designation,
                         ElevationMeters   AS elevation_meters
                  FROM AirportDetails
                  UNION ALL
                  SELECT airport_name          AS airport_name,
                         iata_code             AS iata_code,
                         icao_code             AS icao_code,
                         country               AS country_name,
                         runway_identification AS runway_designation,
                         elevation_meters      AS elevation_meters
                  FROM oneworld_airport_details
                  UNION ALL
                  SELECT Airport_Name     AS airport_name,
                         Iata_Code        AS iata_code,
                         Icao_Code        AS icao_code,
                         Country_Name     AS country_name,
                         Runway_Details   AS runway_designation,
                         Elevation_Meters AS elevation_meters
                  FROM Cargo_Airline_Airport_Details
                  UNION ALL
                  SELECT AirportName       AS airport_name,
                         IataCode          AS iata_code,
                         IcaoCode          AS icao_code,
                         Country           AS country_name,
                         RunwayInformation AS runway_designation,
                         ElevationMeters   AS elevation_meters
                  FROM AirportInformation
                  UNION ALL
                  SELECT AirportName          AS airport_name,
                         IataCode             AS iata_code,
                         IcaoCode             AS icao_code,
                         Country              AS country_name,
                         RunwayIdentification AS runway_designation,
                         ElevationMeters      AS elevation_meters
                  FROM AirportScheduledDestinations
                  UNION ALL
                  SELECT AIRPORT_NAME          AS airport_name,
                         IATA_CODE             AS iata_code,
                         ICAO_CODE             AS icao_code,
                         COUNTRY               AS country_name,
                         RUNWAY_IDENTIFICATION AS runway_designation,
                         ELEVATION_METERS      AS elevation_meters
                  FROM AIRPORT_SCHEDULED_DESTINATIONS
                  UNION ALL
                  SELECT AIRPORT_NAME AS airport_name,
                         IATA_CODE    AS iata_code,
                         ICAO_CODE    AS icao_code,
                         COUNTRY      AS country_name,
                         RUNWAY       AS runway_designation,
                         ELEVATION    AS elevation_meters
                  FROM AIRPORT_SERVICE_DESTINATIONS_01
                  UNION ALL
                  SELECT AirportName          AS airport_name,
                         IataCode             AS iata_code,
                         IcaoCode             AS icao_code,
                         Country              AS country_name,
                         RunwayIdentification AS runway_designation,
                         ElevationMeters      AS elevation_meters
                  FROM ScheduledServiceDestination
                  UNION ALL
                  SELECT AIRPORT_NAME          AS airport_name,
                         IATA_CODE             AS iata_code,
                         ICAO_CODE             AS icao_code,
                         COUNTRY               AS country_name,
                         RUNWAY_IDENTIFICATION AS runway_designation,
                         ELEVATION_METERS      AS elevation_meters
                  FROM AIRPORT_SERVICE_DESTINATIONS),
     ranked_hubs AS (SELECT airport_name,
                            iata_code,
                            country_name,
                            runway_designation,
                            elevation_meters,
                            ROW_NUMBER() OVER (PARTITION BY COALESCE(iata_code, icao_code, airport_name) ORDER BY airport_name) AS rn
                     FROM all_hubs
                     WHERE NOT runway_designation IS NULL
                       AND NOT elevation_meters IS NULL)
SELECT airport_name AS hub_name,
       iata_code    AS hub_iata_code,
       country_name,
       runway_designation,
       elevation_meters
FROM ranked_hubs
WHERE rn = 1
ORDER BY elevation_meters DESC,
         hub_name
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`

## Difficulty

`hard`

# Query #17

## Idealistic Query

```sql
SELECT operator_name,
       scheduled_destination,
       RANK() OVER (PARTITION BY operator_name ORDER BY total_annual_patronage DESC) AS destination_rank, total_annual_patronage,
       airport_count
FROM (SELECT operator_name,
             scheduled_destination,
             SUM(annual_patronage) AS total_annual_patronage,
             COUNT(*)              AS airport_count
      FROM airport_scheduled_destinations
      WHERE NOT operator_name IS NULL
        AND NOT scheduled_destination IS NULL
        AND NOT annual_patronage IS NULL
      GROUP BY operator_name,
               scheduled_destination) AS t
ORDER BY operator_name,
         destination_rank,
         scheduled_destination
```

## Executable Golden Query

```sql
WITH all_destinations AS (SELECT AirportName                     AS airport_name,
                                 AirportOperator                 AS operator_name,
                                 DestinationAirport              AS scheduled_destination,
                                 CAST(AnnualPatronage AS BIGINT) AS annual_patronage
                          FROM ScheduledServiceDestination
                          UNION ALL
                          SELECT AirportName                            AS airport_name,
                                 Operator                               AS operator_name,
                                 ScheduledDestination                   AS scheduled_destination,
                                 CAST(AnnualPassengerTraffic AS BIGINT) AS annual_patronage
                          FROM ScheduledServiceDestinations
                          UNION ALL
                          SELECT AIRPORT_NAME                     AS airport_name,
                                 AIRPORT_OPERATOR                 AS operator_name,
                                 SCHEDULED_DESTINATION            AS scheduled_destination,
                                 CAST(ANNUAL_PATRONAGE AS BIGINT) AS annual_patronage
                          FROM AIRPORT_SERVICE_DESTINATIONS
                          UNION ALL
                          SELECT AIRPORT_NAME                     AS airport_name,
                                 AIRPORT_OPERATOR                 AS operator_name,
                                 SCHEDULED_DESTINATION            AS scheduled_destination,
                                 CAST(ANNUAL_PATRONAGE AS BIGINT) AS annual_patronage
                          FROM AIRPORT_SCHEDULED_DESTINATIONS
                          UNION ALL
                          SELECT AirportName                     AS airport_name,
                                 AirportOperator                 AS operator_name,
                                 ScheduledDestination            AS scheduled_destination,
                                 CAST(AnnualPatronage AS BIGINT) AS annual_patronage
                          FROM AirportScheduledDestinations
                          UNION ALL
                          SELECT AIRPORT_NAME                     AS airport_name,
                                 OPERATOR                         AS operator_name,
                                 DESTINATION                      AS scheduled_destination,
                                 CAST(ANNUAL_PATRONAGE AS BIGINT) AS annual_patronage
                          FROM AIRPORT_SERVICE_DESTINATIONS_01),
     deduped_airport_destinations AS (SELECT airport_name,
                                             operator_name,
                                             scheduled_destination,
                                             MAX(annual_patronage) AS annual_patronage
                                      FROM all_destinations
                                      WHERE NOT operator_name IS NULL
                                        AND NOT scheduled_destination IS NULL
                                        AND NOT annual_patronage IS NULL
                                      GROUP BY airport_name,
                                               operator_name,
                                               scheduled_destination),
     destination_patronage AS (SELECT operator_name,
                                      scheduled_destination,
                                      SUM(annual_patronage) AS total_annual_patronage,
                                      COUNT(*)              AS airport_count
                               FROM deduped_airport_destinations
                               GROUP BY operator_name,
                                        scheduled_destination)
SELECT operator_name,
       scheduled_destination,
       RANK() OVER (PARTITION BY operator_name ORDER BY total_annual_patronage DESC) AS destination_rank, total_annual_patronage,
       airport_count
FROM destination_patronage
ORDER BY operator_name,
         destination_rank,
         scheduled_destination
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`, `noisy_data`

## Difficulty

`medium`

# Query #18

## Idealistic Query

```sql
SELECT organization_name,
       COUNT(DISTINCT line_name) AS line_count
FROM railway_line_organizations
WHERE relationship IN ('operating', 'owning')
  AND NOT organization_name IS NULL
  AND NOT line_name IS NULL
GROUP BY organization_name
ORDER BY line_count DESC,
         organization_name ASC LIMIT 100
```

## Executable Golden Query

```sql
WITH line_org_pairs AS (SELECT line_name     AS line_name,
                               country       AS country,
                               operator_name AS organization_name
                        FROM railway_lines_01
                        UNION ALL
                        SELECT line_name AS line_name,
                               country   AS country,
                               owner     AS organization_name
                        FROM railway_lines_01
                        UNION ALL
                        SELECT LineName     AS line_name,
                               Country      AS country,
                               LineOperator AS organization_name
                        FROM RailwayLines
                        UNION ALL
                        SELECT LineName  AS line_name,
                               Country   AS country,
                               LineOwner AS organization_name
                        FROM RailwayLines
                        UNION ALL
                        SELECT LineName     AS line_name,
                               Country      AS country,
                               LineOperator AS organization_name
                        FROM JapaneseRailwayLines
                        UNION ALL
                        SELECT LineName  AS line_name,
                               Country   AS country,
                               LineOwner AS organization_name
                        FROM JapaneseRailwayLines
                        UNION ALL
                        SELECT LineName         AS line_name,
                               Country          AS country,
                               OperatingCompany AS organization_name
                        FROM RailwayLine_01
                        UNION ALL
                        SELECT LineName     AS line_name,
                               Country      AS country,
                               OwnerCompany AS organization_name
                        FROM RailwayLine_01
                        UNION ALL
                        SELECT LineName     AS line_name,
                               Country      AS country,
                               OperatorName AS organization_name
                        FROM KeihanRailwayLines
                        UNION ALL
                        SELECT LineName AS line_name,
                               Country  AS country,
                               OwnedBy  AS organization_name
                        FROM KeihanRailwayLines
                        UNION ALL
                        SELECT LineName           AS line_name,
                               CountryOfOperation AS country,
                               OperatingAgency    AS organization_name
                        FROM RailwayLine
                        UNION ALL
                        SELECT LineName           AS line_name,
                               CountryOfOperation AS country,
                               OwnershipEntity    AS organization_name
                        FROM RailwayLine
                        UNION ALL
                        SELECT Line_Name     AS line_name,
                               Country       AS country,
                               Line_Operator AS organization_name
                        FROM Connects_With
                        UNION ALL
                        SELECT Line_Name AS line_name,
                               Country   AS country,
                               Owned_By  AS organization_name
                        FROM Connects_With
                        UNION ALL
                        SELECT RouteLabel      AS line_name,
                               Country         AS country,
                               ServiceOperator AS organization_name
                        FROM StadtbahnRouteDetails
                        UNION ALL
                        SELECT Route_Label    AS line_name,
                               Country        AS country,
                               Route_Operator AS organization_name
                        FROM S_Bahn_Route_Details
                        UNION ALL
                        SELECT ServiceName     AS line_name,
                               Country         AS country,
                               ServiceOperator AS organization_name
                        FROM RailServiceRoutes
                        UNION ALL
                        SELECT ServiceLabel AS line_name,
                               Country      AS country,
                               Operator     AS organization_name
                        FROM SBahnServiceRoutes
                        UNION ALL
                        SELECT ServiceLabel    AS line_name,
                               Country         AS country,
                               ServiceOperator AS organization_name
                        FROM RerVaudServiceRoutes
                        UNION ALL
                        SELECT ROUTE_LABEL          AS line_name,
                               COUNTRY_OF_OPERATION AS country,
                               ROUTE_OPERATOR       AS organization_name
                        FROM METRO_TRAM_ROUTE_DETAILS
                        UNION ALL
                        SELECT ROUTE_LABEL          AS line_name,
                               COUNTRY_OF_OPERATION AS country,
                               ROUTE_OWNER          AS organization_name
                        FROM METRO_TRAM_ROUTE_DETAILS),
     deduped_pairs AS (SELECT DISTINCT line_name,
                                       country,
                                       organization_name
                       FROM line_org_pairs
                       WHERE NOT line_name IS NULL
                         AND line_name <> ''
                         AND NOT organization_name IS NULL
                         AND organization_name <> '')
SELECT organization_name,
       COUNT(DISTINCT line_name) AS line_count
FROM deduped_pairs
GROUP BY organization_name
ORDER BY line_count DESC,
         organization_name LIMIT 100
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`, `missing_computation`, `noisy_data`

## Difficulty

`hard`

# Query #19

## Idealistic Query

```sql
SELECT ROW_NUMBER() OVER (ORDER BY social_media_followers DESC, operator_name) AS reach_rank, operator_name,
       country,
       operator_type,
       social_media_followers
FROM operators
WHERE NOT operator_name IS NULL
  AND NOT country IS NULL
  AND NOT operator_type IS NULL
  AND NOT social_media_followers IS NULL
ORDER BY social_media_followers DESC,
         operator_name
```

## Executable Golden Query

```sql
WITH all_operators AS (SELECT AgencyName                           AS operator_name,
                              Country                              AS country,
                              AgencyType                           AS operator_type,
                              CAST(SocialMediaFollowers AS BIGINT) AS social_media_followers
                       FROM TransportationAgencyOperators
                       UNION ALL
                       SELECT Airline_Name                           AS operator_name,
                              Country_Of_Origin                      AS country,
                              Entity_Type                            AS operator_type,
                              CAST(Social_Media_Followers AS BIGINT) AS social_media_followers
                       FROM Airline_Operators
                       UNION ALL
                       SELECT AirlineName                          AS operator_name,
                              CountryOfOrigin                      AS country,
                              EntityType                           AS operator_type,
                              CAST(SocialMediaFollowers AS BIGINT) AS social_media_followers
                       FROM AirlineOperations
                       UNION ALL
                       SELECT AIRLINE_NAME                           AS operator_name,
                              COUNTRY_OF_ORIGIN                      AS country,
                              ENTITY_TYPE                            AS operator_type,
                              CAST(SOCIAL_MEDIA_FOLLOWERS AS BIGINT) AS social_media_followers
                       FROM AIRLINE_OPERATIONS
                       UNION ALL
                       SELECT Airline_Name                           AS operator_name,
                              Country_Of_Origin                      AS country,
                              Entity_Type                            AS operator_type,
                              CAST(Social_Media_Followers AS BIGINT) AS social_media_followers
                       FROM Airline_Operations_01
                       UNION ALL
                       SELECT Agency_Name                            AS operator_name,
                              Country_Of_Origin                      AS country,
                              Agency_Type                            AS operator_type,
                              CAST(Social_Media_Followers AS BIGINT) AS social_media_followers
                       FROM International_Standards_Agencies
                       UNION ALL
                       SELECT Airline_Name                           AS operator_name,
                              Country_Of_Origin                      AS country,
                              Airline_Type                           AS operator_type,
                              CAST(Social_Media_Followers AS BIGINT) AS social_media_followers
                       FROM Airline_Parent_Company),
     ranked_operators AS (SELECT DISTINCT operator_name,
                                          country,
                                          operator_type,
                                          social_media_followers
                          FROM all_operators
                          WHERE NOT operator_name IS NULL
                            AND NOT country IS NULL
                            AND NOT operator_type IS NULL
                            AND NOT social_media_followers IS NULL)
SELECT ROW_NUMBER() OVER (ORDER BY social_media_followers DESC, operator_name) AS reach_rank, operator_name,
       country,
       operator_type,
       social_media_followers
FROM ranked_operators
ORDER BY social_media_followers DESC,
         operator_name
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`, `noisy_data`

## Difficulty

`medium`

# Query #20

## Idealistic Query

```sql
SELECT water_body_name,
       water_body_type,
       country,
       drainage_basin
FROM water_bodies
WHERE NOT country IS NULL
  AND NOT drainage_basin IS NULL
ORDER BY country,
         drainage_basin,
         water_body_name LIMIT 100
```

## Executable Golden Query

```sql
WITH all_water_bodies AS (SELECT water_body_name     AS body_name,
                                 water_body_instance AS body_type,
                                 country             AS country,
                                 drainage_basin      AS drainage_basin
                          FROM ferry_port_water_bodies
                          UNION ALL
                          SELECT Water_Body_Name                                                    AS body_name,
                                 Water_Body_Type                                                    AS body_type,
                                 COALESCE(NULLIF(Bordering_Country, ''), NULLIF(Basin_Country, '')) AS country,
                                 Drainage_Basin_Name                                                AS drainage_basin
                          FROM Global_Water_Bodies
                          UNION ALL
                          SELECT river_name          AS body_name,
                                 water_body_type     AS body_type,
                                 country_name        AS country,
                                 drainage_basin_name AS drainage_basin
                          FROM european_waterways),
     normalized AS (SELECT DISTINCT NULLIF(body_name, '')      AS body_name,
                                    NULLIF(body_type, '')      AS body_type,
                                    NULLIF(country, '')        AS country,
                                    NULLIF(drainage_basin, '') AS drainage_basin
                    FROM all_water_bodies)
SELECT body_name      AS water_body_name,
       body_type      AS water_body_type,
       country        AS country,
       drainage_basin AS drainage_basin
FROM normalized
WHERE NOT country IS NULL
  AND NOT drainage_basin IS NULL
ORDER BY country,
         drainage_basin,
         body_name LIMIT 100
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`, `missing_computation`, `noisy_data`

## Difficulty

`medium`

# Query #21

## Idealistic Query

```sql
SELECT citizenship,
       occupation,
       employer,
       COUNT(*) AS designer_count
FROM designers
WHERE NOT citizenship IS NULL
  AND NOT occupation IS NULL
  AND NOT employer IS NULL
GROUP BY citizenship,
         occupation,
         employer
ORDER BY citizenship,
         occupation,
         employer
```

## Executable Golden Query

```sql
WITH all_designers AS (SELECT nationality      AS citizenship,
                              profession       AS occupation,
                              current_employer AS employer,
                              designer_name    AS person_name
                       FROM v6_engine_designers
                       UNION ALL
                       SELECT Citizenship       AS citizenship,
                              Profession        AS occupation,
                              AssociatedCompany AS employer,
                              EngineerName      AS person_name
                       FROM AerospaceEngineers)
SELECT citizenship,
       occupation,
       employer,
       COUNT(DISTINCT person_name) AS designer_count
FROM all_designers
WHERE NOT citizenship IS NULL
  AND NOT occupation IS NULL
  AND NOT employer IS NULL
GROUP BY citizenship,
         occupation,
         employer
ORDER BY citizenship,
         occupation,
         employer
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`

## Difficulty

`easy`

# Query #22

## Idealistic Query

```sql
SELECT DISTINCT governing_body_name,
                country,
                governing_body_type,
                jurisdiction,
                owned_asset,
                official_website
FROM governing_body_assets
WHERE NOT owned_asset IS NULL
ORDER BY governing_body_name,
         owned_asset
```

## Executable Golden Query

```sql
WITH governing_bodies AS (SELECT AuthorityName      AS governing_body_name,
                                 CountryOfOperation AS country,
                                 TypeOfAuthority    AS governing_body_type,
                                 JurisdictionArea   AS jurisdiction,
                                 AssetsOwned        AS owned_asset,
                                 OfficialWebsiteUrl AS official_website
                          FROM RailwayAuthority)
SELECT DISTINCT governing_body_name,
                country,
                governing_body_type,
                jurisdiction,
                owned_asset,
                official_website
FROM governing_bodies
WHERE NOT owned_asset IS NULL
ORDER BY governing_body_name,
         owned_asset
```

## Challenge Tags

`misnaming`

## Difficulty

`easy`

# Query #23

## Idealistic Query

```sql
SELECT country,
       maintaining_entity,
       COUNT(*)                      AS overlapping_route_count,
       COUNT(DISTINCT overlap_route) AS distinct_overlap_partner_count
FROM routes
WHERE NOT route IS NULL
  AND NOT country IS NULL
  AND NOT maintaining_entity IS NULL
  AND NOT overlap_route IS NULL
GROUP BY country,
         maintaining_entity
ORDER BY country,
         maintaining_entity
```

## Executable Golden Query

```sql
WITH all_overlaps AS (SELECT RouteName                AS route_name,
                             Country                  AS country,
                             MaintainingAuthority     AS maintaining_entity,
                             PartiallyCoincidentRoute AS overlapping_route
                      FROM NationalRouteDetails
                      UNION ALL
                      SELECT Label                     AS route_name,
                             Country                   AS country,
                             Maintained_By             AS maintaining_entity,
                             Partially_Coincident_With AS overlapping_route
                      FROM Coinciding_Routes_Details
                      UNION ALL
                      SELECT Route_Name                AS route_name,
                             Country                   AS country,
                             Maintaining_Authority     AS maintaining_entity,
                             Partially_Coincident_With AS overlapping_route
                      FROM Route_Coincidence_Details
                      UNION ALL
                      SELECT RouteLabel           AS route_name,
                             Country              AS country,
                             MaintainingAuthority AS maintaining_entity,
                             CoincidingRoute      AS overlapping_route
                      FROM NationalRoutesCoincidingWithRoute165
                      UNION ALL
                      SELECT RouteLabel                                          AS route_name,
                             Country                                             AS country,
                             COALESCE(MaintainingAuthority, RouteOwner)          AS maintaining_entity,
                             COALESCE(PartiallyCoincidingRoute, CoincidingRoute) AS overlapping_route
                      FROM CoincidingRoutesDetails
                      UNION ALL
                      SELECT route_name                                   AS route_name,
                             country                                      AS country,
                             COALESCE(maintaining_authority, route_owner) AS maintaining_entity,
                             coinciding_route                             AS overlapping_route
                      FROM national_routes_coinciding_with_route_349
                      UNION ALL
                      SELECT Route_Label           AS route_name,
                             Country               AS country,
                             Maintaining_Authority AS maintaining_entity,
                             Coinciding_Routes     AS overlapping_route
                      FROM National_Routes_Coinciding_With_Route_166),
     dedup AS (SELECT DISTINCT route_name,
                               country,
                               maintaining_entity,
                               overlapping_route
               FROM all_overlaps
               WHERE NOT route_name IS NULL
                 AND NOT country IS NULL
                 AND NOT maintaining_entity IS NULL
                 AND NOT overlapping_route IS NULL)
SELECT country                           AS country,
       maintaining_entity                AS maintaining_entity,
       COUNT(*)                          AS overlapping_route_count,
       COUNT(DISTINCT overlapping_route) AS distinct_overlap_partner_count
FROM dedup
GROUP BY country,
         maintaining_entity
ORDER BY country,
         maintaining_entity
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`

## Difficulty

`medium`

# Query #24

## Idealistic Query

```sql
SELECT alliance_name,
       member_airline,
       reward_program_name,
       program_operator
FROM alliance_member_reward_programs
WHERE NOT alliance_name IS NULL
  AND NOT member_airline IS NULL
  AND NOT reward_program_name IS NULL
  AND NOT program_operator IS NULL
ORDER BY alliance_name,
         member_airline
```

## Executable Golden Query

```sql
WITH alliance_members AS (SELECT DISTINCT AllianceName         AS alliance_name,
                                          AirlineName          AS airline_name,
                                          FrequentFlyerProgram AS reward_program_name
                          FROM SkyTeamMemberAirlines
                          WHERE NOT AllianceName IS NULL
                            AND NOT AirlineName IS NULL
                            AND NOT FrequentFlyerProgram IS NULL
                          UNION
                          SELECT DISTINCT alliance_name          AS alliance_name,
                                          airline_name           AS airline_name,
                                          frequent_flyer_program AS reward_program_name
                          FROM oneworld_member_airlines
                          WHERE NOT alliance_name IS NULL
                            AND NOT airline_name IS NULL
                            AND NOT frequent_flyer_program IS NULL
                          UNION
                          SELECT DISTINCT AllianceMembership AS alliance_name,
                                          AirlineName        AS airline_name,
                                          LoyaltyProgram     AS reward_program_name
                          FROM AirlineOperations
                          WHERE NOT AllianceMembership IS NULL
                            AND NOT AirlineName IS NULL
                            AND NOT LoyaltyProgram IS NULL
                          UNION
                          SELECT DISTINCT ALLIANCE_MEMBERSHIP AS alliance_name,
                                          AIRLINE_NAME        AS airline_name,
                                          LOYALTY_PROGRAM     AS reward_program_name
                          FROM AIRLINE_OPERATIONS
                          WHERE NOT ALLIANCE_MEMBERSHIP IS NULL
                            AND NOT AIRLINE_NAME IS NULL
                            AND NOT LOYALTY_PROGRAM IS NULL
                          UNION
                          SELECT DISTINCT Alliance_Membership    AS alliance_name,
                                          Airline_Name           AS airline_name,
                                          Frequent_Flyer_Program AS reward_program_name
                          FROM Airline_Operations_01
                          WHERE NOT Alliance_Membership IS NULL
                            AND NOT Airline_Name IS NULL
                            AND NOT Frequent_Flyer_Program IS NULL),
     reward_programs AS (SELECT DISTINCT Program_Name     AS reward_program_name,
                                         Airline_Operator AS program_operator
                         FROM Frequent_Flyer_Programs_01
                         WHERE NOT Program_Name IS NULL
                           AND NOT Airline_Operator IS NULL
                         UNION
                         SELECT DISTINCT ProgramName      AS reward_program_name,
                                         OperatingAirline AS program_operator
                         FROM FrequentFlyerPrograms
                         WHERE NOT ProgramName IS NULL
                           AND NOT OperatingAirline IS NULL
                         UNION
                         SELECT DISTINCT ProgramName     AS reward_program_name,
                                         AirlineOperator AS program_operator
                         FROM FrequentFlyerPrograms_01
                         WHERE NOT ProgramName IS NULL
                           AND NOT AirlineOperator IS NULL
                         UNION
                         SELECT DISTINCT program_name      AS reward_program_name,
                                         operating_airline AS program_operator
                         FROM frequent_flyer_programs
                         WHERE NOT program_name IS NULL
                           AND NOT operating_airline IS NULL)
SELECT DISTINCT am.alliance_name       AS alliance_name,
                am.airline_name        AS member_airline,
                am.reward_program_name AS reward_program_name,
                rp.program_operator    AS program_operator
FROM alliance_members AS am
         JOIN reward_programs AS rp
              ON am.reward_program_name = rp.reward_program_name
ORDER BY alliance_name,
         member_airline
```

## Challenge Tags

`misnaming`, `horizontal_table_mismatch`, `vertical_table_mismatch`

## Difficulty

`medium`

# Query #25

## Idealistic Query

```sql
SELECT service_name,
       service_type,
       operator_name,
       country,
       parent_system,
       terminus_station
FROM passenger_services
WHERE NOT service_name IS NULL
  AND NOT service_type IS NULL
  AND NOT operator_name IS NULL
  AND NOT country IS NULL
  AND NOT parent_system IS NULL
ORDER BY parent_system,
         service_name LIMIT 100
```

## Executable Golden Query

```sql
WITH service_itineraries AS (SELECT ServiceLabel                            AS service_name,
                                    ServiceType                             AS service_type,
                                    Operator                                AS operator_name,
                                    Country                                 AS country,
                                    COALESCE(TransportNetwork, NetworkPart) AS parent_system,
                                    TerminusStation                         AS terminus_station
                             FROM SBahnServiceRoutes
                             UNION ALL
                             SELECT ServiceLabel                            AS service_name,
                                    RouteType                               AS service_type,
                                    ServiceOperator                         AS operator_name,
                                    Country                                 AS country,
                                    COALESCE(TransportNetwork, NetworkPart) AS parent_system,
                                    TerminusStation                         AS terminus_station
                             FROM RerVaudServiceRoutes
                             UNION ALL
                             SELECT RouteLabel           AS service_name,
                                    ServiceType          AS service_type,
                                    ServiceOperator      AS operator_name,
                                    Country              AS country,
                                    TransportNetworkName AS parent_system,
                                    RouteTerminus        AS terminus_station
                             FROM StadtbahnRouteDetails
                             UNION ALL
                             SELECT ROUTE_LABEL          AS service_name,
                                    SERVICE_TYPE         AS service_type,
                                    ROUTE_OPERATOR       AS operator_name,
                                    COUNTRY_OF_OPERATION AS country,
                                    TRANSPORT_NETWORK    AS parent_system,
                                    ROUTE_TERMINUS       AS terminus_station
                             FROM METRO_TRAM_ROUTE_DETAILS
                             UNION ALL
                             SELECT ServiceName                               AS service_name,
                                    ServiceType                               AS service_type,
                                    ServiceOperator                           AS operator_name,
                                    Country                                   AS country,
                                    COALESCE(TransportNetwork, NetworkPartOf) AS parent_system,
                                    TerminusStation                           AS terminus_station
                             FROM RailServiceRoutes)
SELECT DISTINCT service_name,
                service_type,
                operator_name,
                country,
                parent_system,
                terminus_station
FROM service_itineraries
WHERE NOT service_name IS NULL
  AND NOT service_type IS NULL
  AND NOT operator_name IS NULL
  AND NOT country IS NULL
  AND NOT parent_system IS NULL
ORDER BY parent_system,
         service_name LIMIT 100
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`, `missing_computation`

## Difficulty

`medium`

# Query #26

## Idealistic Query

```sql
SELECT vessel_class_name,
       vessel_type,
       operating_navy,
       service_entry_year,
       service_retirement_year,
       service_retirement_year - service_entry_year AS service_span_years
FROM vessel_classes
WHERE NOT service_entry_year IS NULL
  AND NOT service_retirement_year IS NULL
ORDER BY service_entry_year,
         vessel_class_name
```

## Executable Golden Query

```sql
WITH all_classes AS (SELECT VesselClassName                      AS vessel_class,
                            COALESCE(VesselSubclass, VesselType) AS vessel_type,
                            OperatingNavy                        AS operating_navy,
                            ServiceEntryDate                     AS service_entry_raw,
                            ServiceRetirementDate                AS service_retirement_raw
                     FROM NavalVesselClasses
                     UNION ALL
                     SELECT ClassName             AS vessel_class,
                            VesselType            AS vessel_type,
                            OperatingNavy         AS operating_navy,
                            ServiceEntryDate      AS service_entry_raw,
                            ServiceRetirementDate AS service_retirement_raw
                     FROM NavalVesselClasses_02
                     UNION ALL
                     SELECT class_name                                   AS vessel_class,
                            COALESCE(subclass_type, classification_type) AS vessel_type,
                            operating_navy                               AS operating_navy,
                            service_entry_date                           AS service_entry_raw,
                            service_retirement_date                      AS service_retirement_raw
                     FROM naval_vessel_classes_01),
     parsed_classes AS (SELECT vessel_class,
                               vessel_type,
                               operating_navy,
                               TRY_CAST(REGEXP_EXTRACT(service_entry_raw, '([0-9]{4})', 1) AS INT)      AS service_entry_year,
                               TRY_CAST(REGEXP_EXTRACT(service_retirement_raw, '([0-9]{4})', 1) AS INT) AS service_retirement_year
                        FROM all_classes
                        WHERE NOT vessel_class IS NULL
                          AND NOT service_entry_raw IS NULL
                          AND service_entry_raw <> ''
                          AND NOT service_retirement_raw IS NULL
                          AND service_retirement_raw <> ''
                          AND NOT TRY_CAST(REGEXP_EXTRACT(service_entry_raw, '([0-9]{4})', 1) AS INT) IS NULL
                          AND NOT TRY_CAST(REGEXP_EXTRACT(service_retirement_raw, '([0-9]{4})', 1) AS INT) IS NULL),
     deduplicated_classes AS (SELECT vessel_class,
                                     MIN(vessel_type)    AS vessel_type,
                                     MIN(operating_navy) AS operating_navy,
                                     service_entry_year,
                                     service_retirement_year
                              FROM parsed_classes
                              GROUP BY vessel_class,
                                       service_entry_year,
                                       service_retirement_year)
SELECT vessel_class                                 AS vessel_class_name,
       vessel_type,
       operating_navy,
       service_entry_year,
       service_retirement_year,
       service_retirement_year - service_entry_year AS service_span_years
FROM deduplicated_classes
ORDER BY service_entry_year,
         vessel_class_name
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`, `missing_computation`, `noisy_data`

## Difficulty

`medium`

# Query #27

## Idealistic Query

```sql
SELECT vessel_class_name,
       lineage_direction,
       related_class_name
FROM vessel_class_lineage
WHERE NOT vessel_class_name IS NULL
  AND NOT related_class_name IS NULL
ORDER BY vessel_class_name,
         lineage_direction,
         related_class_name
```

## Executable Golden Query

```sql
WITH all_classes AS (SELECT VesselClassName  AS class_name,
                            PredecessorClass AS predecessor_class,
                            SuccessorClass   AS successor_class
                     FROM NavalVesselClasses
                     UNION
                     SELECT class_name,
                            predecessor_class,
                            successor_class
                     FROM naval_vessel_classes_01
                     UNION
                     SELECT VESSEL_CLASS_NAME AS class_name,
                            PREDECESSOR_CLASS AS predecessor_class,
                            SUCCESSOR_CLASS   AS successor_class
                     FROM NAVAL_VESSEL_CLASSES
                     UNION
                     SELECT VesselClassName    AS class_name,
                            CAST(NULL AS TEXT) AS predecessor_class,
                            SuccessorClass     AS successor_class
                     FROM NavalVesselClasses_01),
     lineage_links AS (SELECT class_name        AS vessel_class_name,
                              'predecessor'     AS lineage_direction,
                              predecessor_class AS related_class_name
                       FROM all_classes
                       WHERE NOT class_name IS NULL
                         AND NOT predecessor_class IS NULL
                       UNION
                       SELECT class_name      AS vessel_class_name,
                              'successor'     AS lineage_direction,
                              successor_class AS related_class_name
                       FROM all_classes
                       WHERE NOT class_name IS NULL
                         AND NOT successor_class IS NULL)
SELECT vessel_class_name,
       lineage_direction,
       related_class_name
FROM lineage_links
ORDER BY vessel_class_name,
         lineage_direction,
         related_class_name
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`, `missing_computation`

## Difficulty

`medium`

# Query #28

## Idealistic Query

```sql
SELECT countries.country_name,
       COUNT(*) AS home_port_count,
       countries.maritime_identification_digits
FROM countries
         JOIN home_ports
              ON home_ports.country_id = countries.country_id
WHERE NOT countries.maritime_identification_digits IS NULL
GROUP BY countries.country_name,
         countries.maritime_identification_digits
ORDER BY countries.country_name
```

## Executable Golden Query

```sql
WITH home_ports AS (SELECT Country  AS country_name,
                           PortName AS port_name
                    FROM SwedishHeritageShipHomePorts
                    WHERE NOT Country IS NULL
                      AND NOT PortName IS NULL
                    UNION
                    SELECT COUNTRY   AS country_name,
                           PORT_NAME AS port_name
                    FROM LIFEBOAT_HOME_PORT_REGISTRY
                    WHERE NOT COUNTRY IS NULL
                      AND NOT PORT_NAME IS NULL),
     countries_with_ports AS (SELECT country_name,
                                     COUNT(DISTINCT port_name) AS home_port_count
                              FROM home_ports
                              GROUP BY country_name),
     country_ids AS (SELECT Country_Name       AS country_name,
                            Maritime_Id_Digits AS maritime_id_digits
                     FROM Country_Profiles
                     WHERE NOT Country_Name IS NULL
                       AND NOT Maritime_Id_Digits IS NULL
                     UNION ALL
                     SELECT COUNTRY_NAME                   AS country_name,
                            MARITIME_IDENTIFICATION_DIGITS AS maritime_id_digits
                     FROM REGIONAL_COUNTRY_PROFILE
                     WHERE NOT COUNTRY_NAME IS NULL
                       AND NOT MARITIME_IDENTIFICATION_DIGITS IS NULL
                     UNION ALL
                     SELECT country_name,
                            maritime_identification_digits AS maritime_id_digits
                     FROM country_profile
                     WHERE NOT country_name IS NULL
                       AND NOT maritime_identification_digits IS NULL
                     UNION ALL
                     SELECT Country_Name                   AS country_name,
                            Maritime_Identification_Digits AS maritime_id_digits
                     FROM Country_Information
                     WHERE NOT Country_Name IS NULL
                       AND NOT Maritime_Identification_Digits IS NULL
                     UNION ALL
                     SELECT Country_Name                   AS country_name,
                            Maritime_Identification_Digits AS maritime_id_digits
                     FROM Country_Information_01
                     WHERE NOT Country_Name IS NULL
                       AND NOT Maritime_Identification_Digits IS NULL),
     country_ids_dedup AS (SELECT country_name,
                                  MIN(TRY_CAST(maritime_id_digits AS BIGINT)) AS maritime_identification_digits
                           FROM country_ids
                           GROUP BY country_name)
SELECT p.country_name                   AS country_name,
       p.home_port_count                AS home_port_count,
       c.maritime_identification_digits AS maritime_identification_digits
FROM countries_with_ports AS p
         JOIN country_ids_dedup AS c
              ON p.country_name = c.country_name
WHERE NOT c.maritime_identification_digits IS NULL
ORDER BY p.country_name
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`, `noisy_data`

## Difficulty

`medium`

# Query #29

## Idealistic Query

```sql
SELECT country_name,
       iso2_code,
       continent,
       capital_city,
       population,
       nominal_gdp_usd,
       gdp_per_capita_usd,
       area_sq_km,
       population_density_per_sq_km,
       unemployment_rate_pct,
       currency,
       road_traffic_side,
       rail_traffic_side,
       calling_code,
       mains_voltage,
       plug_type
FROM countries
WHERE NOT country_name IS NULL
  AND NOT iso2_code IS NULL
  AND NOT continent IS NULL
  AND NOT capital_city IS NULL
  AND NOT population IS NULL
  AND NOT nominal_gdp_usd IS NULL
  AND NOT gdp_per_capita_usd IS NULL
  AND NOT area_sq_km IS NULL
  AND NOT population_density_per_sq_km IS NULL
  AND NOT unemployment_rate_pct IS NULL
  AND NOT currency IS NULL
  AND NOT road_traffic_side IS NULL
  AND NOT rail_traffic_side IS NULL
  AND NOT calling_code IS NULL
  AND NOT mains_voltage IS NULL
  AND NOT plug_type IS NULL
  AND population > 0
  AND nominal_gdp_usd > 0
  AND area_sq_km > 0
ORDER BY country_name LIMIT 100
```

## Executable Golden Query

```sql
WITH all_profiles AS (SELECT Country_Name                         AS country_name,
                             Iso_Alpha_2_Code                     AS iso_alpha2,
                             Iso_Alpha_3_Code                     AS iso_alpha3,
                             Continent                            AS continent,
                             Capital_City                         AS capital_city,
                             CAST(Population AS DOUBLE)           AS population,
                             CAST(Nominal_Gdp AS DOUBLE)          AS nominal_gdp,
                             CAST(Area AS DOUBLE)                 AS area_sq_km,
                             Currency                             AS currency,
                             Driving_Side                         AS driving_side,
                             Railway_Traffic_Side                 AS railway_traffic_side,
                             CAST(Country_Calling_Code AS DOUBLE) AS calling_code,
                             CAST(Mains_Voltage AS DOUBLE)        AS mains_voltage,
                             Plug_Type                            AS plug_type,
                             CAST(Unemployment_Rate AS DOUBLE)    AS unemployment_rate,
                             1                                    AS source_priority
                      FROM Country_Profiles
                      UNION ALL
                      SELECT COUNTRY_NAME                                 AS country_name,
                             ISO_3166_1_ALPHA_2_CODE                      AS iso_alpha2,
                             ISO_3166_1_ALPHA_3_CODE                      AS iso_alpha3,
                             CONTINENT_NAME                               AS continent,
                             CAPITAL_CITY                                 AS capital_city,
                             CAST(POPULATION_COUNT AS DOUBLE)             AS population,
                             CAST(NOMINAL_GDP AS DOUBLE)                  AS nominal_gdp,
                             CAST(TOTAL_AREA AS DOUBLE)                   AS area_sq_km,
                             NATIONAL_CURRENCY                            AS currency,
                             DRIVING_SIDE                                 AS driving_side,
                             RAILWAY_TRAFFIC_SIDE                         AS railway_traffic_side,
                             CAST(COUNTRY_CALLING_CODE AS DOUBLE)         AS calling_code,
                             CAST(MAINS_VOLTAGE AS DOUBLE)                AS mains_voltage,
                             ELECTRICAL_PLUG_STANDARD                     AS plug_type,
                             CAST(UNEMPLOYMENT_RATE_PERCENTAGE AS DOUBLE) AS unemployment_rate,
                             2                                            AS source_priority
                      FROM REGIONAL_COUNTRY_PROFILE
                      UNION ALL
                      SELECT country_name,
                             iso_3166_1_alpha_2_code              AS iso_alpha2,
                             iso_3166_1_alpha_3_code              AS iso_alpha3,
                             continent,
                             capital_city,
                             CAST(population_count AS DOUBLE)     AS population,
                             CAST(nominal_gdp AS DOUBLE)          AS nominal_gdp,
                             CAST(land_area AS DOUBLE)            AS area_sq_km,
                             national_currency                    AS currency,
                             driving_side,
                             railway_traffic_side,
                             CAST(country_calling_code AS DOUBLE) AS calling_code,
                             CAST(mains_voltage AS DOUBLE)        AS mains_voltage,
                             electrical_plug_standard             AS plug_type,
                             CAST(unemployment_rate AS DOUBLE)    AS unemployment_rate,
                             5                                    AS source_priority
                      FROM country_profile
                      UNION ALL
                      SELECT Country_Name                               AS country_name,
                             Iso_3166_1_Alpha_2_Code                    AS iso_alpha2,
                             Iso_3166_1_Alpha_3_Code                    AS iso_alpha3,
                             Continent                                  AS continent,
                             Capital_City                               AS capital_city,
                             CAST(Total_Population AS DOUBLE)           AS population,
                             CAST(Nominal_Gdp AS DOUBLE)                AS nominal_gdp,
                             CAST(Total_Area AS DOUBLE)                 AS area_sq_km,
                             National_Currency                          AS currency,
                             Driving_Side                               AS driving_side,
                             Railway_Traffic_Side                       AS railway_traffic_side,
                             CAST(International_Calling_Code AS DOUBLE) AS calling_code,
                             CAST(Standard_Mains_Voltage AS DOUBLE)     AS mains_voltage,
                             Electrical_Plug_Standard                   AS plug_type,
                             CAST(National_Unemployment_Rate AS DOUBLE) AS unemployment_rate,
                             4                                          AS source_priority
                      FROM Country_Information
                      UNION ALL
                      SELECT Country_Name                         AS country_name,
                             Iso3166alpha2code                    AS iso_alpha2,
                             Iso3166alpha3code                    AS iso_alpha3,
                             Continent                            AS continent,
                             Capital_City                         AS capital_city,
                             CAST(Population AS DOUBLE)           AS population,
                             CAST(Nominal_Gdp AS DOUBLE)          AS nominal_gdp,
                             CAST(Area AS DOUBLE)                 AS area_sq_km,
                             Currency                             AS currency,
                             Driving_Side                         AS driving_side,
                             Railway_Traffic_Side                 AS railway_traffic_side,
                             CAST(Country_Calling_Code AS DOUBLE) AS calling_code,
                             CAST(Mains_Voltage AS DOUBLE)        AS mains_voltage,
                             Electrical_Plug_Type                 AS plug_type,
                             CAST(Unemployment_Rate AS DOUBLE)    AS unemployment_rate,
                             3                                    AS source_priority
                      FROM Country_Information_01),
     country_rollup AS (SELECT country_name,
                               ARG_MIN(iso_alpha2, source_priority) FILTER(WHERE
      NOT iso_alpha2 IS NULL) AS iso_alpha2, ARG_MIN(continent, source_priority) FILTER(WHERE
      NOT continent IS NULL) AS continent, ARG_MIN(capital_city, source_priority) FILTER(WHERE
      NOT capital_city IS NULL) AS capital_city, ARG_MIN(population, source_priority) FILTER(WHERE
      NOT population IS NULL) AS population, ARG_MIN(nominal_gdp, source_priority) FILTER(WHERE
      NOT nominal_gdp IS NULL) AS nominal_gdp, ARG_MIN(area_sq_km, source_priority) FILTER(WHERE
      NOT area_sq_km IS NULL) AS area_sq_km, ARG_MIN(currency, source_priority) FILTER(WHERE
      NOT currency IS NULL) AS currency, ARG_MIN(driving_side, source_priority) FILTER(WHERE
      NOT driving_side IS NULL) AS driving_side, ARG_MIN(railway_traffic_side, source_priority) FILTER(WHERE
      NOT railway_traffic_side IS NULL) AS railway_traffic_side, ARG_MIN(calling_code, source_priority) FILTER(WHERE
      NOT calling_code IS NULL) AS calling_code, ARG_MIN(mains_voltage, source_priority) FILTER(WHERE
      NOT mains_voltage IS NULL) AS mains_voltage, ARG_MIN(plug_type, source_priority) FILTER(WHERE
      NOT plug_type IS NULL) AS plug_type, ARG_MIN(unemployment_rate, source_priority) FILTER(WHERE
      NOT unemployment_rate IS NULL) AS unemployment_rate
                        FROM all_profiles
                        GROUP BY country_name)
SELECT country_name                       AS country_name,
       iso_alpha2                         AS iso2_code,
       continent                          AS continent,
       capital_city                       AS capital_city,
       CAST(population AS BIGINT)         AS population,
       CAST(nominal_gdp AS BIGINT)        AS nominal_gdp_usd,
       ROUND(nominal_gdp / population, 2) AS gdp_per_capita_usd,
       ROUND(area_sq_km, 2)               AS area_sq_km,
       ROUND(population / area_sq_km, 2)  AS population_density_per_sq_km,
       ROUND(unemployment_rate, 2)        AS unemployment_rate_pct,
       currency                           AS currency,
       driving_side                       AS road_traffic_side,
       railway_traffic_side               AS rail_traffic_side,
       CAST(calling_code AS BIGINT)       AS calling_code,
       CAST(mains_voltage AS BIGINT)      AS mains_voltage,
       plug_type                          AS plug_type
FROM country_rollup
WHERE NOT country_name IS NULL
  AND NOT iso_alpha2 IS NULL
  AND NOT continent IS NULL
  AND NOT capital_city IS NULL
  AND NOT population IS NULL
  AND population > 0
  AND NOT nominal_gdp IS NULL
  AND nominal_gdp > 0
  AND NOT area_sq_km IS NULL
  AND area_sq_km > 0
  AND NOT unemployment_rate IS NULL
  AND NOT currency IS NULL
  AND NOT driving_side IS NULL
  AND NOT railway_traffic_side IS NULL
  AND NOT calling_code IS NULL
  AND NOT mains_voltage IS NULL
  AND NOT plug_type IS NULL
ORDER BY country_name LIMIT 100
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`, `missing_computation`, `noisy_data`

## Difficulty

`medium`

# Query #30

## Idealistic Query

```sql
SELECT country_name,
       water_body_name,
       water_body_type
FROM water_bodies
WHERE NOT country_name IS NULL
  AND NOT water_body_type IS NULL
  AND country_name IN (SELECT DISTINCT country_name
                       FROM home_ports)
ORDER BY country_name,
         water_body_name
```

## Executable Golden Query

```sql
WITH home_port_countries AS (SELECT DISTINCT country
                             FROM (SELECT Country AS country
                                   FROM SwedishHeritageShipHomePorts
                                   WHERE NOT Country IS NULL
                                   UNION ALL
                                   SELECT COUNTRY AS country
                                   FROM LIFEBOAT_HOME_PORT_REGISTRY
                                   WHERE NOT COUNTRY IS NULL) AS hp),
     water_body_countries AS (SELECT water_body_name     AS water_body_name,
                                     water_body_instance AS water_body_type,
                                     country             AS country
                              FROM ferry_port_water_bodies
                              WHERE NOT water_body_name IS NULL
                                AND NOT water_body_instance IS NULL
                                AND NOT country IS NULL
                              UNION
                              SELECT water_body_name     AS water_body_name,
                                     water_body_instance AS water_body_type,
                                     basin_country       AS country
                              FROM ferry_port_water_bodies
                              WHERE NOT water_body_name IS NULL
                                AND NOT water_body_instance IS NULL
                                AND NOT basin_country IS NULL
                              UNION
                              SELECT Water_Body_Name AS water_body_name,
                                     Water_Body_Type AS water_body_type,
                                     Basin_Country   AS country
                              FROM Global_Water_Bodies
                              WHERE NOT Water_Body_Name IS NULL
                                AND NOT Water_Body_Type IS NULL
                                AND NOT Basin_Country IS NULL
                              UNION
                              SELECT Water_Body_Name   AS water_body_name,
                                     Water_Body_Type   AS water_body_type,
                                     Bordering_Country AS country
                              FROM Global_Water_Bodies
                              WHERE NOT Water_Body_Name IS NULL
                                AND NOT Water_Body_Type IS NULL
                                AND NOT Bordering_Country IS NULL
                              UNION
                              SELECT river_name      AS water_body_name,
                                     water_body_type AS water_body_type,
                                     country_name    AS country
                              FROM european_waterways
                              WHERE NOT river_name IS NULL
                                AND NOT water_body_type IS NULL
                                AND NOT country_name IS NULL)
SELECT DISTINCT w.country         AS country_name,
                w.water_body_name AS water_body_name,
                w.water_body_type AS water_body_type
FROM water_body_countries AS w
         JOIN home_port_countries AS h
              ON w.country = h.country
ORDER BY country_name,
         water_body_name
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`

## Difficulty

`medium`

# Query #31

## Idealistic Query

```sql
SELECT manufacturer_name,
       COUNT(DISTINCT registered_vessel_id)                                   AS registered_vessel_count,
       COUNT(DISTINCT vessel_class_id)                                        AS vessel_class_count,
       COUNT(DISTINCT registered_vessel_id) + COUNT(DISTINCT vessel_class_id) AS total_appearances
FROM manufacturer_appearances
WHERE NOT manufacturer_name IS NULL
GROUP BY manufacturer_name
ORDER BY total_appearances DESC,
         manufacturer_name ASC LIMIT 100
```

## Executable Golden Query

```sql
WITH ship_records AS (SELECT ShipManufacturer AS manufacturer_name,
                             CASE
                                 WHEN NOT ImoNumber IS NULL
                                     THEN 'IMO:' || CAST(CAST(ImoNumber AS BIGINT) AS TEXT)
                                 WHEN NOT ShipName IS NULL
                                     THEN 'NAME:' || ShipName
                                 END          AS vessel_key
                      FROM RegisteredShips_01
                      UNION ALL
                      SELECT shipbuilder AS manufacturer_name,
                             CASE
                                 WHEN NOT imo_number IS NULL
                                     THEN 'IMO:' || CAST(CAST(imo_number AS BIGINT) AS TEXT)
                                 WHEN NOT ship_name IS NULL
                                     THEN 'NAME:' || ship_name
                                 END     AS vessel_key
                      FROM registered_ships_01
                      UNION ALL
                      SELECT Shipbuilder AS manufacturer_name,
                             CASE
                                 WHEN NOT Imo_Number IS NULL
                                     THEN 'IMO:' || CAST(CAST(Imo_Number AS BIGINT) AS TEXT)
                                 WHEN NOT Ship_Name IS NULL
                                     THEN 'NAME:' || Ship_Name
                                 END     AS vessel_key
                      FROM Registered_Ships
                      UNION ALL
                      SELECT ShipManufacturer AS manufacturer_name,
                             CASE
                                 WHEN NOT ImoNumber IS NULL
                                     THEN 'IMO:' || CAST(CAST(ImoNumber AS BIGINT) AS TEXT)
                                 WHEN NOT ShipName IS NULL
                                     THEN 'NAME:' || ShipName
                                 END          AS vessel_key
                      FROM RegisteredShips_02
                      UNION ALL
                      SELECT Shipbuilder AS manufacturer_name,
                             CASE
                                 WHEN NOT Imo_Number IS NULL
                                     THEN 'IMO:' || CAST(CAST(Imo_Number AS BIGINT) AS TEXT)
                                 WHEN NOT Ship_Name IS NULL
                                     THEN 'NAME:' || Ship_Name
                                 END     AS vessel_key
                      FROM Registered_Ships_Details
                      UNION ALL
                      SELECT ShipManufacturer AS manufacturer_name,
                             CASE
                                 WHEN NOT ImoNumber IS NULL
                                     THEN 'IMO:' || CAST(CAST(ImoNumber AS BIGINT) AS TEXT)
                                 WHEN NOT ShipName IS NULL
                                     THEN 'NAME:' || ShipName
                                 END          AS vessel_key
                      FROM RegisteredShips
                      UNION ALL
                      SELECT SHIP_MANUFACTURER AS manufacturer_name,
                             CASE
                                 WHEN NOT IMO_NUMBER IS NULL
                                     THEN 'IMO:' || CAST(CAST(IMO_NUMBER AS BIGINT) AS TEXT)
                                 WHEN NOT SHIP_NAME IS NULL
                                     THEN 'NAME:' || SHIP_NAME
                                 END           AS vessel_key
                      FROM REGISTERED_SHIPS_DETAILS_01),
     ship_counts AS (SELECT manufacturer_name,
                            COUNT(DISTINCT vessel_key) AS registered_vessel_count
                     FROM ship_records
                     WHERE NOT manufacturer_name IS NULL
                       AND NOT vessel_key IS NULL
                     GROUP BY manufacturer_name),
     class_records AS (SELECT Shipyard  AS manufacturer_name,
                              ClassName AS class_name
                       FROM NavalVesselClasses_02
                       UNION ALL
                       SELECT VesselManufacturer AS manufacturer_name,
                              VesselClassName    AS class_name
                       FROM NavalVesselClasses
                       UNION ALL
                       SELECT shipbuilder AS manufacturer_name,
                              class_name  AS class_name
                       FROM naval_vessel_classes_01
                       UNION ALL
                       SELECT VesselManufacturer AS manufacturer_name,
                              VesselClassName    AS class_name
                       FROM NavalVesselClasses_01
                       UNION ALL
                       SELECT VESSEL_MANUFACTURER AS manufacturer_name,
                              VESSEL_CLASS_NAME   AS class_name
                       FROM NAVAL_VESSEL_CLASSES),
     class_counts AS (SELECT manufacturer_name,
                             COUNT(DISTINCT class_name) AS vessel_class_count
                      FROM class_records
                      WHERE NOT manufacturer_name IS NULL
                        AND NOT class_name IS NULL
                      GROUP BY manufacturer_name)
SELECT COALESCE(s.manufacturer_name, c.manufacturer_name)                         AS manufacturer_name,
       COALESCE(s.registered_vessel_count, 0)                                     AS registered_vessel_count,
       COALESCE(c.vessel_class_count, 0)                                          AS vessel_class_count,
       COALESCE(s.registered_vessel_count, 0) + COALESCE(c.vessel_class_count, 0) AS total_appearances
FROM ship_counts AS s
         FULL OUTER JOIN class_counts AS c
                         ON s.manufacturer_name = c.manufacturer_name
ORDER BY total_appearances DESC,
         manufacturer_name LIMIT 100
```

## Challenge Tags

`misnaming`, `column_mismatch`, `horizontal_table_mismatch`, `vertical_table_mismatch`, `missing_computation`,
`noisy_data`

## Difficulty

`hard`

# Query #32

## Idealistic Query

```sql
SELECT administrative_territory,
       RANK() OVER (PARTITION BY country, administrative_territory ORDER BY length_meters DESC) AS length_rank, street_name,
       street_type,
       country,
       length_meters
FROM thoroughfares
WHERE NOT length_meters IS NULL
ORDER BY administrative_territory,
         length_rank,
         street_name LIMIT 100
```

## Executable Golden Query

```sql
WITH all_streets AS (SELECT Street_Name           AS street_name,
                            Administrative_Entity AS administrative_territory,
                            Country               AS country,
                            Street_Type           AS street_type,
                            Street_Length         AS length_meters
                     FROM Paris_Streets
                     UNION
                     SELECT street_name,
                            COALESCE(district, administrative_entity) AS administrative_territory,
                            country,
                            street_type,
                            street_length_km * 1000.0                 AS length_meters
                     FROM tehran_metro_street_details
                     UNION
                     SELECT MotorwayName              AS street_name,
                            AdministrativeArea        AS administrative_territory,
                            Country                   AS country,
                            RoadType                  AS street_type,
                            MotorwayLengthKm * 1000.0 AS length_meters
                     FROM MotorwaysManagedByNationalHighways
                     UNION
                     SELECT RouteName               AS street_name,
                            AdministrativeTerritory AS administrative_territory,
                            Country                 AS country,
                            RouteType               AS street_type,
                            RouteLengthKm * 1000.0  AS length_meters
                     FROM NationalRouteDetails),
     ranked_streets AS (SELECT administrative_territory,
                               street_name,
                               street_type,
                               country,
                               length_meters,
                               RANK() OVER (PARTITION BY country, administrative_territory ORDER BY length_meters DESC) AS length_rank
                        FROM all_streets
                        WHERE NOT length_meters IS NULL)
SELECT administrative_territory AS administrative_territory,
       length_rank              AS length_rank,
       street_name              AS street_name,
       street_type              AS street_type,
       country                  AS country,
       length_meters            AS length_meters
FROM ranked_streets
ORDER BY administrative_territory,
         length_rank,
         street_name LIMIT 100
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`, `missing_computation`, `noisy_data`

## Difficulty

`medium`

# Query #33

## Idealistic Query

```sql
SELECT COALESCE(r.country, s.country) AS country,
       r.route_corridors,
       s.street_segments,
       CASE
           WHEN NOT r.route_corridors IS NULL AND NOT s.street_segments IS NULL
               THEN ROUND(s.street_segments * 1.0 / r.route_corridors, 2)
           END                        AS street_segments_per_route
FROM route_corridors_by_country AS r
         FULL OUTER JOIN street_segments_by_country AS s
                         ON r.country = s.country
ORDER BY country
```

## Executable Golden Query

```sql
WITH route_corridors AS (SELECT DISTINCT route_name,
                                         country
                         FROM (SELECT RoadLabel AS route_name,
                                      Country   AS country
                               FROM ConnectsWith
                               UNION ALL
                               SELECT LABEL   AS route_name,
                                      COUNTRY AS country
                               FROM CONNECTS_WITH_01
                               UNION ALL
                               SELECT ROAD_NAME AS route_name,
                                      COUNTRY   AS country
                               FROM CONNECTS_WITH_02
                               UNION ALL
                               SELECT Line_Name AS route_name,
                                      Country   AS country
                               FROM Connects_With
                               UNION ALL
                               SELECT LineName AS route_name,
                                      Country  AS country
                               FROM RailwayLines
                               UNION ALL
                               SELECT LINE_NAME AS route_name,
                                      COUNTRY   AS country
                               FROM RAILWAY_LINES
                               UNION ALL
                               SELECT line_name AS route_name,
                                      country   AS country
                               FROM railway_lines_01
                               UNION ALL
                               SELECT LineName AS route_name,
                                      Country  AS country
                               FROM RailwayLine_01
                               UNION ALL
                               SELECT LineName AS route_name,
                                      Country  AS country
                               FROM JapaneseRailwayLines
                               UNION ALL
                               SELECT LineName AS route_name,
                                      Country  AS country
                               FROM KeihanRailwayLines
                               UNION ALL
                               SELECT LineName           AS route_name,
                                      CountryOfOperation AS country
                               FROM RailwayLine
                               UNION ALL
                               SELECT RouteName AS route_name,
                                      Country   AS country
                               FROM NationalRouteDetails
                               UNION ALL
                               SELECT MotorwayName AS route_name,
                                      Country      AS country
                               FROM MotorwaysManagedByNationalHighways) AS routes
                         WHERE NOT route_name IS NULL
                           AND NOT country IS NULL),
     street_segments AS (SELECT DISTINCT street_name,
                                         country
                         FROM (SELECT StreetName AS street_name,
                                      Country    AS country
                               FROM TramStreetLocations
                               UNION ALL
                               SELECT STREET_LABEL AS street_name,
                                      COUNTRY      AS country
                               FROM ROSTOCK_STREET_DETAILS
                               UNION ALL
                               SELECT Street_Name AS street_name,
                                      Country     AS country
                               FROM Paris_Streets
                               UNION ALL
                               SELECT street_name AS street_name,
                                      country     AS country
                               FROM tehran_metro_street_details) AS streets
                         WHERE NOT street_name IS NULL
                           AND NOT country IS NULL),
     route_counts AS (SELECT country,
                             COUNT(*) AS route_corridors
                      FROM route_corridors
                      GROUP BY country),
     street_counts AS (SELECT country,
                              COUNT(*) AS street_segments
                       FROM street_segments
                       GROUP BY country)
SELECT COALESCE(r.country, s.country) AS country,
       r.route_corridors              AS route_corridors,
       s.street_segments              AS street_segments,
       CASE
           WHEN NOT r.route_corridors IS NULL AND NOT s.street_segments IS NULL
               THEN ROUND(s.street_segments * 1.0 / r.route_corridors, 2)
           END                        AS street_segments_per_route
FROM route_counts AS r
         FULL OUTER JOIN street_counts AS s
                         ON r.country = s.country
ORDER BY country
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`, `missing_computation`

## Difficulty

`hard`

# Query #34

## Idealistic Query

```sql
SELECT railway_line_name,
       country,
       operator_name,
       track_gauge,
       opening_date
FROM railway_lines
WHERE NOT country IS NULL
  AND NOT operator_name IS NULL
  AND NOT track_gauge IS NULL
  AND NOT opening_date IS NULL
ORDER BY country,
         railway_line_name LIMIT 100
```

## Executable Golden Query

```sql
WITH all_lines AS (SELECT line_name             AS line_name,
                          country               AS country,
                          operator_name         AS operator_name,
                          track_gauge           AS track_gauge,
                          official_opening_date AS opening_date
                   FROM railway_lines_01
                   UNION ALL
                   SELECT LineName                          AS line_name,
                          Country                           AS country,
                          COALESCE(LineOperator, LineOwner) AS operator_name,
                          TrackGauge                        AS track_gauge,
                          OfficialOpeningDate               AS opening_date
                   FROM RailwayLines
                   UNION ALL
                   SELECT LineName                          AS line_name,
                          Country                           AS country,
                          COALESCE(LineOperator, LineOwner) AS operator_name,
                          TrackGauge                        AS track_gauge,
                          OfficialOpeningDate               AS opening_date
                   FROM JapaneseRailwayLines
                   UNION ALL
                   SELECT LineName                                 AS line_name,
                          Country                                  AS country,
                          COALESCE(OperatingCompany, OwnerCompany) AS operator_name,
                          TrackGauge                               AS track_gauge,
                          OfficialOpeningDate                      AS opening_date
                   FROM RailwayLine_01
                   UNION ALL
                   SELECT LineName                        AS line_name,
                          Country                         AS country,
                          COALESCE(OperatorName, OwnedBy) AS operator_name,
                          TrackGauge                      AS track_gauge,
                          OfficialOpeningDate             AS opening_date
                   FROM KeihanRailwayLines
                   UNION ALL
                   SELECT LineName                                   AS line_name,
                          CountryOfOperation                         AS country,
                          COALESCE(OperatingAgency, OwnershipEntity) AS operator_name,
                          CAST(TrackGaugeMm AS TEXT)                 AS track_gauge,
                          OfficialOpeningDate                        AS opening_date
                   FROM RailwayLine
                   UNION ALL
                   SELECT Line_Name             AS line_name,
                          Country               AS country,
                          Line_Operator         AS operator_name,
                          Track_Gauge           AS track_gauge,
                          Official_Opening_Date AS opening_date
                   FROM Connects_With
                   UNION ALL
                   SELECT ServiceName         AS line_name,
                          Country             AS country,
                          ServiceOperator     AS operator_name,
                          TrackGauge          AS track_gauge,
                          OfficialOpeningDate AS opening_date
                   FROM RailwayServiceItinerary)
SELECT DISTINCT line_name     AS railway_line_name,
                country       AS country,
                operator_name AS operator_name,
                track_gauge   AS track_gauge,
                opening_date  AS opening_date
FROM all_lines
WHERE NOT country IS NULL
  AND NOT operator_name IS NULL
  AND NOT track_gauge IS NULL
  AND NOT opening_date IS NULL
ORDER BY country,
         railway_line_name LIMIT 100
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`, `missing_computation`, `noisy_data`

## Difficulty

`hard`

# Query #35

## Idealistic Query

```sql
SELECT DISTINCT p.place_name,
                p.administrative_area,
                p.country_name,
                p.population,
                p.area_sq_km
FROM places AS p
         JOIN hub_services AS hs
              ON hs.place_id = p.place_id
WHERE NOT p.place_name IS NULL
  AND NOT p.country_name IS NULL
  AND NOT p.population IS NULL
  AND NOT p.area_sq_km IS NULL
ORDER BY p.country_name,
         p.place_name
```

## Executable Golden Query

```sql
WITH places AS (SELECT CITY_NAME                 AS place_name,
                       COALESCE(STATE, DISTRICT) AS administrative_area,
                       COUNTRY                   AS country_name,
                       POPULATION                AS population,
                       AREA                      AS area_sq_km,
                       1                         AS source_priority
                FROM PLACE_SERVED_BY_TRANSPORT_HUB
                UNION ALL
                SELECT CITY_NAME             AS place_name,
                       ADMINISTRATIVE_ENTITY AS administrative_area,
                       COUNTRY_NAME          AS country_name,
                       POPULATION_COUNT      AS population,
                       AREA_SQ_KM            AS area_sq_km,
                       2                     AS source_priority
                FROM PLACE_SERVED_BY_TRANSPORT_HUB_01
                UNION ALL
                SELECT CITY_NAME             AS place_name,
                       ADMINISTRATIVE_REGION AS administrative_area,
                       COUNTRY_NAME          AS country_name,
                       POPULATION            AS population,
                       AREA_KM2              AS area_sq_km,
                       3                     AS source_priority
                FROM AIRPORT_SCHEDULED_SERVICE_DESTINATIONS
                UNION ALL
                SELECT CityName             AS place_name,
                       AdministrativeRegion AS administrative_area,
                       CountryName          AS country_name,
                       PopulationTotal      AS population,
                       AreaSqKm             AS area_sq_km,
                       4                    AS source_priority
                FROM AirportServedCities
                UNION ALL
                SELECT municipality_name     AS place_name,
                       administrative_entity AS administrative_area,
                       country_name          AS country_name,
                       population_count      AS population,
                       area_sq_km            AS area_sq_km,
                       5                     AS source_priority
                FROM municipalities_served_by_airports
                UNION ALL
                SELECT MunicipalityName     AS place_name,
                       AdministrativeEntity AS administrative_area,
                       CountryName          AS country_name,
                       PopulationCount      AS population,
                       AreaSqKm             AS area_sq_km,
                       6                    AS source_priority
                FROM MunicipalitiesServedByAirports),
     ranked_places AS (SELECT place_name,
                              administrative_area,
                              country_name,
                              population,
                              area_sq_km,
                              ROW_NUMBER() OVER (
      PARTITION BY LOWER(place_name), LOWER(country_name)
      ORDER BY source_priority, population DESC, area_sq_km DESC
    ) AS rn
                       FROM places
                       WHERE NOT place_name IS NULL
                         AND NOT country_name IS NULL
                         AND NOT population IS NULL
                         AND NOT area_sq_km IS NULL)
SELECT place_name                 AS place_name,
       administrative_area        AS administrative_area,
       country_name               AS country_name,
       CAST(population AS BIGINT) AS population,
       area_sq_km                 AS area_sq_km
FROM ranked_places
WHERE rn = 1
ORDER BY country_name,
         place_name
```

## Challenge Tags

`misnaming`, `column_mismatch`, `horizontal_table_mismatch`, `vertical_table_mismatch`, `noisy_data`

## Difficulty

`medium`

# Query #36

## Idealistic Query

```sql
SELECT race_name,
       current_stage,
       stage_number,
       stage_date,
       starting_point,
       ending_point,
       previous_stage,
       next_stage
FROM road_bicycle_racing_stages
WHERE NOT race_name IS NULL
  AND NOT current_stage IS NULL
  AND NOT stage_number IS NULL
  AND NOT stage_date IS NULL
  AND NOT starting_point IS NULL
  AND NOT ending_point IS NULL
  AND NOT previous_stage IS NULL
  AND NOT next_stage IS NULL
ORDER BY race_name,
         stage_date,
         current_stage LIMIT 100
```

## Executable Golden Query

```sql
WITH unified_stages AS (SELECT stage_label                AS stage_label,
                               event_series               AS race_name,
                               CAST(stage_number AS TEXT) AS stage_number,
                               event_date                 AS stage_date,
                               start_point                AS start_point,
                               end_point                  AS end_point,
                               previous_stage             AS previous_stage,
                               next_stage                 AS next_stage,
                               sport_type                 AS sport_type
                        FROM giro_d_italia_stages_from_sanremo
                        UNION ALL
                        SELECT STAGE_LABEL                AS stage_label,
                               TOUR_NAME                  AS race_name,
                               CAST(STAGE_NUMBER AS TEXT) AS stage_number,
                               STAGE_DATE                 AS stage_date,
                               START_POINT                AS start_point,
                               END_POINT                  AS end_point,
                               PREVIOUS_STAGE             AS previous_stage,
                               NEXT_STAGE                 AS next_stage,
                               SPORT_TYPE                 AS sport_type
                        FROM TOUR_DE_FRANCE_STAGES
                        UNION ALL
                        SELECT Stage_Label                AS stage_label,
                               Tour_Edition               AS race_name,
                               CAST(Stage_Number AS TEXT) AS stage_number,
                               Stage_Date                 AS stage_date,
                               Start_Point                AS start_point,
                               End_Point                  AS end_point,
                               Previous_Stage             AS previous_stage,
                               Next_Stage                 AS next_stage,
                               Sport_Type                 AS sport_type
                        FROM Tour_De_France_Stages_01
                        UNION ALL
                        SELECT StageLabel                AS stage_label,
                               RaceEdition               AS race_name,
                               CAST(StageNumber AS TEXT) AS stage_number,
                               StageDate                 AS stage_date,
                               StartPoint                AS start_point,
                               EndPoint                  AS end_point,
                               PreviousStage             AS previous_stage,
                               NextStage                 AS next_stage,
                               SportType                 AS sport_type
                        FROM GiroDItaliaStagesFromPotenza
                        UNION ALL
                        SELECT StageLabel                AS stage_label,
                               TourEdition               AS race_name,
                               CAST(StageNumber AS TEXT) AS stage_number,
                               StageDate                 AS stage_date,
                               StartPoint                AS start_point,
                               EndPoint                  AS end_point,
                               PreviousStage             AS previous_stage,
                               NextStage                 AS next_stage,
                               SportType                 AS sport_type
                        FROM TourDeFranceStageDetails
                        UNION ALL
                        SELECT StageLabel                AS stage_label,
                               TourName                  AS race_name,
                               CAST(StageNumber AS TEXT) AS stage_number,
                               StageDate                 AS stage_date,
                               StartingPoint             AS start_point,
                               DestinationPoint          AS end_point,
                               PreviousStage             AS previous_stage,
                               NextStage                 AS next_stage,
                               SportType                 AS sport_type
                        FROM CyclingStages),
     deduped AS (SELECT DISTINCT race_name,
                                 stage_label,
                                 stage_number,
                                 stage_date,
                                 start_point,
                                 end_point,
                                 previous_stage,
                                 next_stage
                 FROM unified_stages
                 WHERE sport_type = 'road bicycle racing'
                   AND NOT race_name IS NULL
                   AND NOT stage_label IS NULL
                   AND NOT stage_number IS NULL
                   AND NOT stage_date IS NULL
                   AND NOT start_point IS NULL
                   AND NOT end_point IS NULL
                   AND NOT previous_stage IS NULL
                   AND NOT next_stage IS NULL)
SELECT race_name      AS race_name,
       stage_label    AS current_stage,
       stage_number   AS stage_number,
       stage_date     AS stage_date,
       start_point    AS starting_point,
       end_point      AS ending_point,
       previous_stage AS previous_stage,
       next_stage     AS next_stage
FROM deduped
ORDER BY race_name,
         stage_date,
         current_stage LIMIT 100
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`, `noisy_data`

## Difficulty

`medium`

# Query #37

## Idealistic Query

```sql
SELECT country_name,
       maritime_id_digits,
       active_hub_count
FROM countries
WHERE NOT country_name IS NULL
  AND NOT maritime_id_digits IS NULL
  AND active_hub_count > 0
ORDER BY country_name ASC
```

## Executable Golden Query

```sql
WITH raw_countries AS (SELECT Country_Name                           AS country_name,
                              TRY_CAST(Maritime_Id_Digits AS BIGINT) AS maritime_id_digits
                       FROM Country_Profiles
                       UNION ALL
                       SELECT COUNTRY_NAME                                       AS country_name,
                              TRY_CAST(MARITIME_IDENTIFICATION_DIGITS AS BIGINT) AS maritime_id_digits
                       FROM REGIONAL_COUNTRY_PROFILE
                       UNION ALL
                       SELECT country_name,
                              TRY_CAST(maritime_identification_digits AS BIGINT) AS maritime_id_digits
                       FROM country_profile
                       UNION ALL
                       SELECT Country_Name                                       AS country_name,
                              TRY_CAST(Maritime_Identification_Digits AS BIGINT) AS maritime_id_digits
                       FROM Country_Information
                       UNION ALL
                       SELECT Country_Name                                       AS country_name,
                              TRY_CAST(Maritime_Identification_Digits AS BIGINT) AS maritime_id_digits
                       FROM Country_Information_01),
     country_mid AS (SELECT LOWER(country_name)     AS country_key,
                            MIN(country_name)       AS country_name,
                            MAX(maritime_id_digits) AS maritime_id_digits
                     FROM raw_countries
                     WHERE NOT maritime_id_digits IS NULL
                     GROUP BY LOWER(country_name)),
     raw_airports AS (SELECT AirportName       AS airport_name,
                             Country           AS country_name,
                             OperationalStatus AS status
                      FROM SkyTeamAirportHubs
                      UNION ALL
                      SELECT airport_name,
                             country,
                             current_status AS status
                      FROM airport_information
                      UNION ALL
                      SELECT AirportName       AS airport_name,
                             CountryName       AS country_name,
                             OperationalStatus AS status
                      FROM AirportDetails
                      UNION ALL
                      SELECT airport_name,
                             country,
                             current_status AS status
                      FROM oneworld_airport_details
                      UNION ALL
                      SELECT Airport_Name   AS airport_name,
                             Country_Name   AS country_name,
                             Current_Status AS status
                      FROM Cargo_Airline_Airport_Details
                      UNION ALL
                      SELECT AirportName   AS airport_name,
                             Country       AS country_name,
                             CurrentStatus AS status
                      FROM AirportInformation
                      UNION ALL
                      SELECT AirportName       AS airport_name,
                             Country           AS country_name,
                             OperationalStatus AS status
                      FROM AirportScheduledDestinations
                      UNION ALL
                      SELECT AirportName       AS airport_name,
                             Country           AS country_name,
                             OperationalStatus AS status
                      FROM ScheduledServiceDestinations
                      UNION ALL
                      SELECT AirportName       AS airport_name,
                             Country           AS country_name,
                             OperationalStatus AS status
                      FROM ScheduledServiceDestination
                      UNION ALL
                      SELECT AIRPORT_NAME       AS airport_name,
                             COUNTRY            AS country_name,
                             OPERATIONAL_STATUS AS status
                      FROM AIRPORT_SCHEDULED_DESTINATIONS
                      UNION ALL
                      SELECT AIRPORT_NAME       AS airport_name,
                             COUNTRY            AS country_name,
                             OPERATIONAL_STATUS AS status
                      FROM AIRPORT_SERVICE_DESTINATIONS
                      UNION ALL
                      SELECT AIRPORT_NAME AS airport_name,
                             COUNTRY      AS country_name,
                             USAGE_STATUS AS status
                      FROM AIRPORT_SERVICE_DESTINATIONS_01),
     active_airport_hubs AS (SELECT LOWER(country_name)          AS country_key,
                                    COUNT(DISTINCT airport_name) AS active_hub_count
                             FROM raw_airports
                             WHERE NOT country_name IS NULL
                               AND NOT airport_name IS NULL
                               AND LOWER(status) = 'in use'
                             GROUP BY LOWER(country_name))
SELECT c.country_name       AS country_name,
       c.maritime_id_digits AS maritime_id_digits,
       a.active_hub_count   AS active_hub_count
FROM country_mid AS c
         JOIN active_airport_hubs AS a
              ON c.country_key = a.country_key
ORDER BY c.country_name
```

## Challenge Tags

`misnaming`, `horizontal_table_mismatch`, `vertical_table_mismatch`, `missing_computation`, `noisy_data`

## Difficulty

`hard`

# Query #38

## Idealistic Query

```sql
SELECT transport_network,
       asset_name,
       asset_category,
       station_type,
       asset_operator,
       administrative_area,
       country,
       latitude,
       longitude,
       line_name,
       service_name,
       onestop_id
FROM transport_assets
WHERE asset_category IN ('stop', 'terminus')
ORDER BY transport_network,
         asset_name
```

## Executable Golden Query

```sql
WITH unified_assets AS (SELECT TRANSPORT_NETWORK     AS transport_network,
                               STATION_NAME          AS asset_name,
                               'stop'                AS asset_category,
                               STATION_TYPE          AS station_type,
                               OWNER                 AS asset_operator,
                               ADMINISTRATIVE_ENTITY AS administrative_area,
                               COUNTRY               AS country,
                               LATITUDE              AS latitude,
                               LONGITUDE             AS longitude,
                               RAIL_LINE             AS line_name,
                               SERVICE_LINE          AS service_name,
                               ONESTOP_ID            AS onestop_id
                        FROM CONNECTICUT_DOT_TRAIN_STATIONS
                        UNION ALL
                        SELECT Transport_Network     AS transport_network,
                               Station_Name          AS asset_name,
                               'terminus'            AS asset_category,
                               Station_Type          AS station_type,
                               Operator              AS asset_operator,
                               Administrative_Entity AS administrative_area,
                               Country               AS country,
                               Latitude              AS latitude,
                               Longitude             AS longitude,
                               Connecting_Line       AS line_name,
                               Connecting_Service    AS service_name,
                               Onestop_Id            AS onestop_id
                        FROM Terminus
                        UNION ALL
                        SELECT RAILWAY_LINE          AS transport_network,
                               STATION_NAME          AS asset_name,
                               'stop'                AS asset_category,
                               STATION_TYPE          AS station_type,
                               STATION_OPERATOR      AS asset_operator,
                               ADMINISTRATIVE_ENTITY AS administrative_area,
                               COUNTRY               AS country,
                               LATITUDE              AS latitude,
                               LONGITUDE             AS longitude,
                               RAILWAY_LINE          AS line_name,
                               CAST(NULL AS TEXT)    AS service_name,
                               UIC_CODE              AS onestop_id
                        FROM RAILWAY_STATIONS_MANAGED_BY_SISTEMI_TERRITORIALI)
SELECT DISTINCT transport_network,
                asset_name,
                asset_category,
                station_type,
                asset_operator,
                administrative_area,
                country,
                latitude,
                longitude,
                line_name,
                service_name,
                onestop_id
FROM unified_assets
ORDER BY transport_network,
         asset_name
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`, `missing_computation`, `noisy_data`

## Difficulty

`easy`

# Query #39

## Idealistic Query

```sql
SELECT DISTINCT a.airport_name,
                a.iata_code,
                a.country
FROM airports AS a
         JOIN airline_hubs AS h
              ON h.airport_id = a.airport_id
         JOIN scheduled_destinations AS d
              ON d.airport_id = a.airport_id
WHERE NOT a.airport_name IS NULL
  AND NOT a.iata_code IS NULL
  AND NOT a.country IS NULL
ORDER BY a.airport_name
```

## Executable Golden Query

```sql
WITH hub_airports_raw AS (SELECT AirportName AS airport_name,
                                 IataCode    AS iata_code,
                                 Country     AS country
                          FROM SkyTeamAirportHubs
                          UNION ALL
                          SELECT airport_name AS airport_name,
                                 iata_code    AS iata_code,
                                 country      AS country
                          FROM airport_information
                          UNION ALL
                          SELECT AirportName AS airport_name,
                                 IataCode    AS iata_code,
                                 CountryName AS country
                          FROM AirportDetails
                          UNION ALL
                          SELECT airport_name AS airport_name,
                                 iata_code    AS iata_code,
                                 country      AS country
                          FROM oneworld_airport_details
                          UNION ALL
                          SELECT Airport_Name AS airport_name,
                                 Iata_Code    AS iata_code,
                                 Country_Name AS country
                          FROM Cargo_Airline_Airport_Details
                          UNION ALL
                          SELECT AirportName AS airport_name,
                                 IataCode    AS iata_code,
                                 Country     AS country
                          FROM AirportInformation),
     hub_airports AS (SELECT airport_name,
                             MIN(iata_code) AS iata_code,
                             MIN(country)   AS country
                      FROM hub_airports_raw
                      WHERE NOT airport_name IS NULL
                        AND NOT iata_code IS NULL
                        AND NOT country IS NULL
                      GROUP BY airport_name),
     scheduled_destinations_raw AS (SELECT DestinationAirport AS airport_name
                                    FROM ScheduledServiceDestination
                                    UNION ALL
                                    SELECT ScheduledDestination AS airport_name
                                    FROM ScheduledServiceDestinations
                                    UNION ALL
                                    SELECT SCHEDULED_DESTINATION AS airport_name
                                    FROM AIRPORT_SERVICE_DESTINATIONS
                                    UNION ALL
                                    SELECT SCHEDULED_DESTINATION AS airport_name
                                    FROM AIRPORT_SCHEDULED_DESTINATIONS
                                    UNION ALL
                                    SELECT ScheduledDestination AS airport_name
                                    FROM AirportScheduledDestinations
                                    UNION ALL
                                    SELECT DESTINATION AS airport_name
                                    FROM AIRPORT_SERVICE_DESTINATIONS_01),
     scheduled_destinations AS (SELECT DISTINCT airport_name
                                FROM scheduled_destinations_raw
                                WHERE NOT airport_name IS NULL)
SELECT h.airport_name AS airport_name,
       h.iata_code    AS iata_code,
       h.country      AS country
FROM hub_airports AS h
         INNER JOIN scheduled_destinations AS s
                    ON h.airport_name = s.airport_name
ORDER BY airport_name
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`, `missing_computation`

## Difficulty

`hard`

# Query #40

## Idealistic Query

```sql
SELECT route_name,
       overlap_route_count,
       direct_connection_count,
       CASE
           WHEN overlap_route_count > direct_connection_count
               THEN 'more_overlap_routes'
           WHEN overlap_route_count < direct_connection_count
               THEN 'more_direct_connections'
           ELSE 'same_count'
           END AS comparison_result
FROM route_relationship_stats
ORDER BY overlap_route_count DESC,
         direct_connection_count DESC,
         route_name ASC LIMIT 100
```

## Executable Golden Query

```sql
WITH overlap_edges AS (SELECT DISTINCT route_name,
                                       related_route
                       FROM (SELECT RouteName                AS route_name,
                                    PartiallyCoincidentRoute AS related_route
                             FROM NationalRouteDetails
                             UNION ALL
                             SELECT Label                     AS route_name,
                                    Partially_Coincident_With AS related_route
                             FROM Coinciding_Routes_Details
                             UNION ALL
                             SELECT Route_Name            AS route_name,
                                    Coincident_With_Route AS related_route
                             FROM Route_Coincidence_Details
                             UNION ALL
                             SELECT Route_Name                AS route_name,
                                    Partially_Coincident_With AS related_route
                             FROM Route_Coincidence_Details
                             UNION ALL
                             SELECT RouteLabel      AS route_name,
                                    CoincidingRoute AS related_route
                             FROM NationalRoutesCoincidingWithRoute165
                             UNION ALL
                             SELECT RouteLabel      AS route_name,
                                    CoincidingRoute AS related_route
                             FROM CoincidingRoutesDetails
                             UNION ALL
                             SELECT RouteLabel               AS route_name,
                                    PartiallyCoincidingRoute AS related_route
                             FROM CoincidingRoutesDetails
                             UNION ALL
                             SELECT route_name,
                                    coinciding_route AS related_route
                             FROM national_routes_coinciding_with_route_349
                             UNION ALL
                             SELECT Route_Label       AS route_name,
                                    Coinciding_Routes AS related_route
                             FROM National_Routes_Coinciding_With_Route_166) AS x
                       WHERE NOT route_name IS NULL
                         AND NOT related_route IS NULL),
     connection_edges AS (SELECT DISTINCT route_name,
                                          related_route
                          FROM (SELECT RoadLabel      AS route_name,
                                       ConnectedRoads AS related_route
                                FROM ConnectsWith
                                WHERE LOWER(COALESCE(RoadInstance, '')) LIKE '%road%'
                                UNION ALL
                                SELECT LABEL         AS route_name,
                                       CONNECTS_WITH AS related_route
                                FROM CONNECTS_WITH_01
                                WHERE LOWER(COALESCE(INSTANCE_OF, '')) LIKE '%road%'
                                UNION ALL
                                SELECT ROAD_NAME        AS route_name,
                                       CONNECTED_ROUTES AS related_route
                                FROM CONNECTS_WITH_02
                                WHERE LOWER(COALESCE(ROAD_TYPE, '')) LIKE '%road%'
                                   OR LOWER(COALESCE(ROAD_TYPE, '')) LIKE '%highway%'
                                UNION ALL
                                SELECT Line_Name       AS route_name,
                                       Connected_Lines AS related_route
                                FROM Connects_With
                                WHERE LOWER(COALESCE(Line_Instance, '')) LIKE '%road%'
                                   OR LOWER(COALESCE(Line_Instance, '')) LIKE '%highway%') AS y
                          WHERE NOT route_name IS NULL
                            AND NOT related_route IS NULL),
     overlap_counts AS (SELECT route_name,
                               COUNT(DISTINCT related_route) AS overlap_route_count
                        FROM overlap_edges
                        GROUP BY route_name),
     connection_counts AS (SELECT route_name,
                                  COUNT(DISTINCT related_route) AS direct_connection_count
                           FROM connection_edges
                           GROUP BY route_name)
SELECT COALESCE(o.route_name, c.route_name)   AS route_name,
       COALESCE(o.overlap_route_count, 0)     AS overlap_route_count,
       COALESCE(c.direct_connection_count, 0) AS direct_connection_count,
       CASE
           WHEN COALESCE(o.overlap_route_count, 0) > COALESCE(c.direct_connection_count, 0)
               THEN 'more_overlap_routes'
           WHEN COALESCE(o.overlap_route_count, 0) < COALESCE(c.direct_connection_count, 0)
               THEN 'more_direct_connections'
           ELSE 'same_count'
           END                                AS comparison_result
FROM overlap_counts AS o
         FULL OUTER JOIN connection_counts AS c
                         ON o.route_name = c.route_name
ORDER BY overlap_route_count DESC,
         direct_connection_count DESC,
         route_name LIMIT 100
```

## Challenge Tags

`misnaming`, `horizontal_table_mismatch`, `vertical_table_mismatch`, `missing_computation`, `noisy_data`

## Difficulty

`hard`

# Query #41

## Idealistic Query

```sql
SELECT gauge_width_category,
       COUNT(*) AS railway_line_count
FROM railway_lines
WHERE NOT gauge_width_category IS NULL
GROUP BY gauge_width_category
ORDER BY railway_line_count DESC,
         gauge_width_category ASC
```

## Executable Golden Query

```sql
WITH all_lines AS (SELECT country,
                          line_name,
                          track_gauge
                   FROM railway_lines_01
                   UNION ALL
                   SELECT Country    AS country,
                          LineName   AS line_name,
                          TrackGauge AS track_gauge
                   FROM RailwayLines
                   UNION ALL
                   SELECT COUNTRY     AS country,
                          LINE_NAME   AS line_name,
                          TRACK_GAUGE AS track_gauge
                   FROM RAILWAY_LINES
                   UNION ALL
                   SELECT Country    AS country,
                          LineName   AS line_name,
                          TrackGauge AS track_gauge
                   FROM JapaneseRailwayLines
                   UNION ALL
                   SELECT Country    AS country,
                          LineName   AS line_name,
                          TrackGauge AS track_gauge
                   FROM RailwayLine_01
                   UNION ALL
                   SELECT Country    AS country,
                          LineName   AS line_name,
                          TrackGauge AS track_gauge
                   FROM KeihanRailwayLines
                   UNION ALL
                   SELECT CountryOfOperation AS country,
                          LineName           AS line_name,
                          TrackGaugeMm       AS track_gauge
                   FROM RailwayLine
                   UNION ALL
                   SELECT Country     AS country,
                          Line_Name   AS line_name,
                          Track_Gauge AS track_gauge
                   FROM Connects_With),
     distinct_lines AS (SELECT DISTINCT country,
                                        line_name,
                                        track_gauge
                        FROM all_lines
                        WHERE NOT line_name IS NULL
                          AND NOT track_gauge IS NULL),
     all_gauges AS (SELECT GaugeLabel      AS gauge_label,
                           RailwayCategory AS category_text,
                           CommonsCategory AS alt_category_text,
                           GaugeSubclass   AS gauge_subclass
                    FROM RailwayTrackGaugeSpecifications_01
                    UNION ALL
                    SELECT GaugeLabel      AS gauge_label,
                           MainCategory    AS category_text,
                           CommonsCategory AS alt_category_text,
                           GaugeSubclass   AS gauge_subclass
                    FROM RailwayTrackGaugeSpecifications_02
                    UNION ALL
                    SELECT Gauge_Label      AS gauge_label,
                           Main_Category    AS category_text,
                           Commons_Category AS alt_category_text,
                           Gauge_Subclass   AS gauge_subclass
                    FROM Railway_Track_Gauge_Specifications
                    UNION ALL
                    SELECT GaugeLabel      AS gauge_label,
                           MainCategory    AS category_text,
                           CommonsCategory AS alt_category_text,
                           GaugeSubclass   AS gauge_subclass
                    FROM RailwayTrackGaugeSpecifications),
     gauge_categories AS (SELECT gauge_label,
                                 REGEXP_REPLACE(
                                         COALESCE(
                                                 MAX(category_text) FILTER(WHERE
          NOT category_text IS NULL),
                                                 MAX(alt_category_text) FILTER(WHERE
          NOT alt_category_text IS NULL),
                                                 MAX(gauge_subclass) FILTER(WHERE
          NOT gauge_subclass IS NULL),
                                                 gauge_label
                                         ),
                                         '^Category:',
                                         ''
                                 ) AS gauge_width_category
                          FROM all_gauges
                          GROUP BY gauge_label)
SELECT gc.gauge_width_category AS gauge_width_category,
       COUNT(*)                AS railway_line_count
FROM distinct_lines AS dl
         JOIN gauge_categories AS gc
              ON dl.track_gauge = gc.gauge_label
GROUP BY gc.gauge_width_category
ORDER BY railway_line_count DESC,
         gauge_width_category
```

## Challenge Tags

`misnaming`, `column_mismatch`, `horizontal_table_mismatch`, `vertical_table_mismatch`, `missing_computation`,
`noisy_data`

## Difficulty

`hard`

# Query #42

## Idealistic Query

```sql
SELECT ROW_NUMBER() OVER (ORDER BY ship_count DESC, avg_gross_tonnage DESC, port_of_registry) AS port_rank, port_of_registry,
       ship_count,
       avg_gross_tonnage
FROM (SELECT port_of_registry,
             COUNT(DISTINCT ship_id)      AS ship_count,
             ROUND(AVG(gross_tonnage), 2) AS avg_gross_tonnage
      FROM ships
      WHERE NOT gross_tonnage IS NULL
      GROUP BY port_of_registry) AS t
ORDER BY port_rank LIMIT 100
```

## Executable Golden Query

```sql
WITH all_ships AS (SELECT COALESCE(CAST(TRY_CAST(ImoNumber AS BIGINT) AS TEXT), ShipName) AS ship_id,
                          PortOfRegistry                                                  AS port_of_registry,
                          GrossTonnage                                                    AS gross_tonnage
                   FROM RegisteredShips_01
                   UNION ALL
                   SELECT COALESCE(CAST(TRY_CAST(imo_number AS BIGINT) AS TEXT), ship_name) AS ship_id,
                          port_of_registry                                                  AS port_of_registry,
                          gross_tonnage                                                     AS gross_tonnage
                   FROM registered_ships_01
                   UNION ALL
                   SELECT COALESCE(CAST(TRY_CAST(Imo_Number AS BIGINT) AS TEXT), Ship_Name) AS ship_id,
                          Port_Of_Registry                                                  AS port_of_registry,
                          Gross_Tonnage                                                     AS gross_tonnage
                   FROM Registered_Ships
                   UNION ALL
                   SELECT COALESCE(CAST(TRY_CAST(ImoNumber AS BIGINT) AS TEXT), ShipName) AS ship_id,
                          PortOfRegistry                                                  AS port_of_registry,
                          GrossTonnage                                                    AS gross_tonnage
                   FROM RegisteredShips_02
                   UNION ALL
                   SELECT COALESCE(CAST(TRY_CAST(Imo_Number AS BIGINT) AS TEXT), Ship_Name) AS ship_id,
                          Port_Of_Registry                                                  AS port_of_registry,
                          Gross_Tonnage                                                     AS gross_tonnage
                   FROM Registered_Ships_Details
                   UNION ALL
                   SELECT COALESCE(CAST(TRY_CAST(ImoNumber AS BIGINT) AS TEXT), ShipName) AS ship_id,
                          PortOfRegistry                                                  AS port_of_registry,
                          GrossTonnage                                                    AS gross_tonnage
                   FROM RegisteredShips
                   UNION ALL
                   SELECT COALESCE(CAST(TRY_CAST(IMO_NUMBER AS BIGINT) AS TEXT), SHIP_NAME) AS ship_id,
                          PORT_OF_REGISTRY                                                  AS port_of_registry,
                          GROSS_TONNAGE                                                     AS gross_tonnage
                   FROM REGISTERED_SHIPS_DETAILS_01),
     deduped_ships AS (SELECT ship_id,
                              port_of_registry,
                              MAX(gross_tonnage) AS gross_tonnage
                       FROM all_ships
                       WHERE NOT gross_tonnage IS NULL
                       GROUP BY ship_id,
                                port_of_registry),
     port_stats AS (SELECT port_of_registry,
                           COUNT(*)           AS ship_count,
                           AVG(gross_tonnage) AS avg_gross_tonnage
                    FROM deduped_ships
                    GROUP BY port_of_registry)
SELECT ROW_NUMBER()                   OVER (ORDER BY ship_count DESC, avg_gross_tonnage DESC, port_of_registry) AS port_rank, port_of_registry,
       ship_count,
       ROUND(avg_gross_tonnage, 2) AS avg_gross_tonnage
FROM port_stats
ORDER BY port_rank LIMIT 100
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`, `missing_computation`, `noisy_data`

## Difficulty

`medium`

# Query #43

## Idealistic Query

```sql
SELECT DISTINCT reference_type,
                reference_name,
                reference_description
FROM "references"
WHERE reference_type IN ('engine layout', 'wheel arrangement')
  AND NOT reference_name IS NULL
  AND NOT reference_description IS NULL
ORDER BY reference_type,
         reference_name
```

## Executable Golden Query

```sql
WITH engine_layouts AS (SELECT DISTINCT ENGINE_TYPE        AS reference_name,
                                        ENGINE_DESCRIPTION AS reference_description
                        FROM AIRCRAFT_ENGINE_CONFIGURATIONS
                        WHERE NOT ENGINE_TYPE IS NULL
                          AND NOT ENGINE_DESCRIPTION IS NULL),
     wheel_arrangements AS (SELECT Wheel_Arrangement_Label       AS reference_name,
                                   Wheel_Arrangement_Description AS reference_description
                            FROM Locomotive_Wheel_Arrangements
                            WHERE NOT Wheel_Arrangement_Label IS NULL
                              AND NOT Wheel_Arrangement_Description IS NULL
                            UNION
                            SELECT WheelArrangementCode        AS reference_name,
                                   WheelArrangementDescription AS reference_description
                            FROM LocomotiveWheelArrangements
                            WHERE NOT WheelArrangementCode IS NULL
                              AND NOT WheelArrangementDescription IS NULL
                            UNION
                            SELECT WheelArrangementLabel       AS reference_name,
                                   WheelArrangementDescription AS reference_description
                            FROM MalletLocomotiveWheelArrangements
                            WHERE NOT WheelArrangementLabel IS NULL
                              AND NOT WheelArrangementDescription IS NULL)
SELECT 'engine layout' AS reference_type,
       reference_name,
       reference_description
FROM engine_layouts
UNION ALL
SELECT 'wheel arrangement' AS reference_type,
       reference_name,
       reference_description
FROM wheel_arrangements
ORDER BY reference_type,
         reference_name
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`

## Difficulty

`easy`

# Query #44

## Idealistic Query

```sql
SELECT railway_line,
       country,
       line_type,
       opening_year,
       current_usage_status
FROM railway_lines
WHERE opening_year < 1920
  AND NOT current_usage_status IS NULL
ORDER BY opening_year ASC,
         railway_line ASC,
         line_type ASC,
         current_usage_status ASC LIMIT 100
```

## Executable Golden Query

```sql
WITH all_lines AS (SELECT LineName            AS line_name,
                          Country             AS country,
                          CAST(NULL AS TEXT)  AS line_type,
                          OfficialOpeningDate AS opening_raw,
                          UsageStatus         AS usage_status
                   FROM JapaneseRailwayLines
                   UNION ALL
                   SELECT LineName            AS line_name,
                          CountryOfOperation  AS country,
                          LineType            AS line_type,
                          OfficialOpeningDate AS opening_raw,
                          CurrentState        AS usage_status
                   FROM RailwayLine
                   UNION ALL
                   SELECT Line_Name             AS line_name,
                          Country               AS country,
                          Line_Instance         AS line_type,
                          Official_Opening_Date AS opening_raw,
                          Usage_Status          AS usage_status
                   FROM Connects_With
                   UNION ALL
                   SELECT ServiceName          AS line_name,
                          Country              AS country,
                          ServiceType          AS line_type,
                          ServiceInceptionDate AS opening_raw,
                          ServiceStatus        AS usage_status
                   FROM RailServiceRoutes
                   UNION ALL
                   SELECT ServiceName                                  AS line_name,
                          Country                                      AS country,
                          ServiceType                                  AS line_type,
                          COALESCE(OfficialOpeningDate, InceptionDate) AS opening_raw,
                          CurrentStatus                                AS usage_status
                   FROM RailwayServiceItinerary),
     prepared AS (SELECT line_name,
                         country,
                         line_type,
                         TRY_CAST(REGEXP_EXTRACT(opening_raw, '([0-9]{4})', 1) AS INT) AS opening_year,
                         usage_status
                  FROM all_lines)
SELECT DISTINCT line_name    AS railway_line,
                country,
                line_type,
                opening_year,
                usage_status AS current_usage_status
FROM prepared
WHERE NOT usage_status IS NULL
  AND opening_year < 1920
ORDER BY opening_year,
         railway_line,
         line_type,
         current_usage_status LIMIT 100
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`, `missing_computation`, `noisy_data`

## Difficulty

`medium`

# Query #45

## Idealistic Query

```sql
SELECT event_name,
       event_type,
       event_date,
       location,
       participant
FROM events
WHERE is_transport_related = TRUE
  AND NOT event_type IS NULL
  AND NOT event_date IS NULL
  AND NOT location IS NULL
  AND NOT participant IS NULL
ORDER BY event_date LIMIT 100
```

## Executable Golden Query

```sql
WITH all_events AS (SELECT EventLabel       AS event_name,
                           EventInstance    AS event_type,
                           EventDate        AS event_date,
                           EventLocation    AS event_location,
                           EventParticipant AS participant
                    FROM HistoricalAirportEvents
                    UNION ALL
                    SELECT Event_Name                             AS event_name,
                           Event_Type                             AS event_type,
                           COALESCE(Event_Date, Event_Start_Date) AS event_date,
                           Event_Location                         AS event_location,
                           Involved_Participant                   AS participant
                    FROM Historical_Transport_Events
                    UNION ALL
                    SELECT EventName                           AS event_name,
                           EventType                           AS event_type,
                           COALESCE(EventDate, EventStartDate) AS event_date,
                           EventLocation                       AS event_location,
                           EventParticipant                    AS participant
                    FROM PublicTransportEvent
                    UNION ALL
                    SELECT Event_Name                             AS event_name,
                           Event_Type                             AS event_type,
                           COALESCE(Event_Start_Date, Event_Year) AS event_date,
                           Venue                                  AS event_location,
                           Key_Participant                        AS participant
                    FROM Global_Rail_Transport_Events
                    UNION ALL
                    SELECT EventName          AS event_name,
                           EventType          AS event_type,
                           EventStartTime     AS event_date,
                           EventLocation      AS event_location,
                           NotableParticipant AS participant
                    FROM PublicTransportEvent_01)
SELECT DISTINCT event_name     AS event_name,
                event_type     AS event_type,
                event_date     AS event_date,
                event_location AS location,
                participant    AS participant
FROM all_events
WHERE NOT event_name IS NULL
  AND NOT event_type IS NULL
  AND NOT event_date IS NULL
  AND NOT event_location IS NULL
  AND NOT participant IS NULL
ORDER BY event_date LIMIT 100
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`, `missing_computation`

## Difficulty

`medium`

# Query #46

## Idealistic Query

```sql
SELECT parent_organization,
       subsidiary_country,
       COUNT(*) AS subsidiary_count
FROM matched_subsidiaries
WHERE NOT parent_organization IS NULL
  AND NOT subsidiary_country IS NULL
GROUP BY parent_organization,
         subsidiary_country
ORDER BY parent_organization,
         subsidiary_country
```

## Executable Golden Query

```sql
WITH parent_links AS (SELECT DISTINCT parent_name,
                                      subsidiary_name
                      FROM (SELECT EntityName           AS parent_name,
                                   SubsidiaryDepartment AS subsidiary_name
                            FROM ParentCompany
                            UNION ALL
                            SELECT Airline_Name        AS parent_name,
                                   Subsidiary_Airlines AS subsidiary_name
                            FROM Airline_Parent_Company
                            UNION ALL
                            SELECT ENTITY_NAME           AS parent_name,
                                   SUBSIDIARY_DEPARTMENT AS subsidiary_name
                            FROM PARENT_COMPANY
                            UNION ALL
                            SELECT Airline_Name        AS parent_name,
                                   Subsidiary_Airlines AS subsidiary_name
                            FROM Airline_Operations_01
                            UNION ALL
                            SELECT Company_Name AS parent_name,
                                   Subsidiary   AS subsidiary_name
                            FROM Transport_Company_Parent_Organizations) AS p
                      WHERE NOT parent_name IS NULL
                        AND NOT subsidiary_name IS NULL),
     subsidiary_locations AS (SELECT DISTINCT subsidiary_name,
                                              country
                              FROM (SELECT INSTITUTION_NAME AS subsidiary_name,
                                           COUNTRY          AS country
                                    FROM SUBSIDIARIES
                                    UNION ALL
                                    SELECT TerminalName AS subsidiary_name,
                                           Country      AS country
                                    FROM Subsidiary
                                    UNION ALL
                                    SELECT INSTITUTION_NAME AS subsidiary_name,
                                           COUNTRY          AS country
                                    FROM SUBSIDIARY_01) AS s
                              WHERE NOT subsidiary_name IS NULL
                                AND NOT country IS NULL),
     matched_subsidiaries AS (SELECT DISTINCT p.parent_name,
                                              s.subsidiary_name,
                                              s.country
                              FROM parent_links AS p
                                       JOIN subsidiary_locations AS s
                                            ON p.subsidiary_name = s.subsidiary_name)
SELECT parent_name                     AS parent_organization,
       country                         AS subsidiary_country,
       COUNT(DISTINCT subsidiary_name) AS subsidiary_count
FROM matched_subsidiaries
GROUP BY 1,
         2
ORDER BY 1,
         2
```

## Challenge Tags

`misnaming`, `horizontal_table_mismatch`, `vertical_table_mismatch`, `missing_computation`

## Difficulty

`medium`

# Query #47

## Idealistic Query

```sql
SELECT continent_name,
       population,
       area_sq_km,
       ROUND(population * 1.0 / area_sq_km, 2) AS population_density_per_sq_km
FROM continents
WHERE NOT population IS NULL
  AND NOT area_sq_km IS NULL
ORDER BY population DESC
```

## Executable Golden Query

```sql
WITH all_continents AS (SELECT RegionName                         AS continent_name,
                               RegionType                         AS entity_type,
                               CAST(AreaSqKm AS DOUBLE)           AS area_sq_km,
                               CAST(PopulationEstimate AS DOUBLE) AS population
                        FROM Continent
                        UNION ALL
                        SELECT Continent_Name                       AS continent_name,
                               Instance_Type                        AS entity_type,
                               CAST(Continent_Area AS DOUBLE)       AS area_sq_km,
                               CAST(Continent_Population AS DOUBLE) AS population
                        FROM Continental_Entities
                        UNION ALL
                        SELECT Continent_Name                      AS continent_name,
                               Instance_Type                       AS entity_type,
                               CAST(Total_Area AS DOUBLE)          AS area_sq_km,
                               CAST(Population_Estimate AS DOUBLE) AS population
                        FROM Continental_Data),
     deduplicated AS (SELECT continent_name,
                             MAX(area_sq_km) AS area_sq_km,
                             MAX(population) AS population
                      FROM all_continents
                      WHERE entity_type = 'continent'
                        AND NOT area_sq_km IS NULL
                        AND NOT population IS NULL
                      GROUP BY continent_name)
SELECT continent_name,
       CAST(population AS BIGINT)        AS population,
       CAST(area_sq_km AS BIGINT)        AS area_sq_km,
       ROUND(population / area_sq_km, 2) AS population_density_per_sq_km
FROM deduplicated
ORDER BY population DESC
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`, `incorrect_filter_condition`, `noisy_data`

## Difficulty

`easy`

# Query #48

## Idealistic Query

```sql
SELECT airline_name,
       country,
       official_website,
       social_media_followers
FROM airlines
WHERE NOT official_website IS NULL
  AND NOT social_media_followers IS NULL
ORDER BY social_media_followers DESC,
         airline_name
```

## Executable Golden Query

```sql
WITH all_airlines AS (SELECT AirlineName          AS airline_name,
                             CountryOfOrigin      AS country,
                             WebsiteUrl           AS official_website,
                             CAST(NULL AS DOUBLE) AS social_media_followers,
                             EntityType           AS entity_type
                      FROM AirlineFleetAndOperations
                      UNION ALL
                      SELECT Airline_Name           AS airline_name,
                             Country_Of_Origin      AS country,
                             Website_Url            AS official_website,
                             Social_Media_Followers AS social_media_followers,
                             Entity_Type            AS entity_type
                      FROM Airline_Operators
                      UNION ALL
                      SELECT AirlineName          AS airline_name,
                             CountryOfOrigin      AS country,
                             OfficialWebsite      AS official_website,
                             CAST(NULL AS DOUBLE) AS social_media_followers,
                             EntityType           AS entity_type
                      FROM AirlinesOperatingAirbusA300
                      UNION ALL
                      SELECT Airline_Name           AS airline_name,
                             Country_Of_Origin      AS country,
                             Official_Website       AS official_website,
                             Social_Media_Followers AS social_media_followers,
                             Entity_Type            AS entity_type
                      FROM Airline_Operations_01
                      UNION ALL
                      SELECT AirlineName          AS airline_name,
                             CountryOfOrigin      AS country,
                             OfficialWebsite      AS official_website,
                             CAST(NULL AS DOUBLE) AS social_media_followers,
                             EntityType           AS entity_type
                      FROM AirlineOperationsAndHistory
                      UNION ALL
                      SELECT AIRLINE_NAME           AS airline_name,
                             COUNTRY_OF_ORIGIN      AS country,
                             OFFICIAL_WEBSITE       AS official_website,
                             SOCIAL_MEDIA_FOLLOWERS AS social_media_followers,
                             ENTITY_TYPE            AS entity_type
                      FROM AIRLINE_OPERATIONS
                      UNION ALL
                      SELECT AirlineName          AS airline_name,
                             CountryOfOrigin      AS country,
                             OfficialWebsite      AS official_website,
                             SocialMediaFollowers AS social_media_followers,
                             EntityType           AS entity_type
                      FROM AirlineOperations
                      UNION ALL
                      SELECT Airline_Name           AS airline_name,
                             Country_Of_Origin      AS country,
                             Official_Website       AS official_website,
                             Social_Media_Followers AS social_media_followers,
                             Airline_Type           AS entity_type
                      FROM Airline_Parent_Company),
     deduped_airlines AS (SELECT airline_name,
                                 MAX(country)                AS country,
                                 MAX(official_website)       AS official_website,
                                 MAX(social_media_followers) AS social_media_followers
                          FROM all_airlines
                          WHERE NOT airline_name IS NULL
                            AND NOT entity_type IS NULL
                            AND LOWER(entity_type) LIKE '%airline%'
                          GROUP BY airline_name)
SELECT airline_name           AS airline_name,
       country                AS country,
       official_website       AS official_website,
       social_media_followers AS social_media_followers
FROM deduped_airlines
WHERE NOT official_website IS NULL
  AND NOT social_media_followers IS NULL
ORDER BY social_media_followers DESC,
         airline_name
```

## Challenge Tags

`misnaming`, `vertical_table_mismatch`, `incorrect_filter_condition`, `noisy_data`

## Difficulty

`medium`

# Query #49

## Idealistic Query

```sql
SELECT c.country_name                   AS country,
       COUNT(DISTINCT wb.water_body_id) AS water_body_count,
       COUNT(DISTINCT hp.home_port_id)  AS home_port_count
FROM countries AS c
         JOIN water_bodies AS wb
              ON wb.country_id = c.country_id
         JOIN home_ports AS hp
              ON hp.country_id = c.country_id
WHERE NOT c.country_name IS NULL
GROUP BY c.country_name
ORDER BY c.country_name
```

## Executable Golden Query

```sql
WITH countries AS (SELECT DISTINCT Country_Name AS country
                   FROM Country_Profiles
                   WHERE NOT Country_Name IS NULL
                   UNION
                   SELECT DISTINCT COUNTRY_NAME AS country
                   FROM REGIONAL_COUNTRY_PROFILE
                   WHERE NOT COUNTRY_NAME IS NULL
                   UNION
                   SELECT DISTINCT country_name AS country
                   FROM country_profile
                   WHERE NOT country_name IS NULL
                   UNION
                   SELECT DISTINCT Country_Name AS country
                   FROM Country_Information
                   WHERE NOT Country_Name IS NULL
                   UNION
                   SELECT DISTINCT Country_Name AS country
                   FROM Country_Information_01
                   WHERE NOT Country_Name IS NULL),
     water_body_country_pairs AS (SELECT DISTINCT water_body_name AS water_body,
                                                  country
                                  FROM ferry_port_water_bodies
                                  WHERE NOT water_body_name IS NULL
                                    AND NOT country IS NULL
                                  UNION
                                  SELECT DISTINCT water_body_name AS water_body,
                                                  basin_country   AS country
                                  FROM ferry_port_water_bodies
                                  WHERE NOT water_body_name IS NULL
                                    AND NOT basin_country IS NULL
                                  UNION
                                  SELECT DISTINCT Water_Body_Name   AS water_body,
                                                  Bordering_Country AS country
                                  FROM Global_Water_Bodies
                                  WHERE NOT Water_Body_Name IS NULL
                                    AND NOT Bordering_Country IS NULL
                                  UNION
                                  SELECT DISTINCT Water_Body_Name AS water_body,
                                                  Basin_Country   AS country
                                  FROM Global_Water_Bodies
                                  WHERE NOT Water_Body_Name IS NULL
                                    AND NOT Basin_Country IS NULL
                                  UNION
                                  SELECT DISTINCT river_name   AS water_body,
                                                  country_name AS country
                                  FROM european_waterways
                                  WHERE NOT river_name IS NULL
                                    AND NOT country_name IS NULL),
     home_port_country_pairs AS (SELECT DISTINCT PortName AS home_port,
                                                 Country  AS country
                                 FROM SwedishHeritageShipHomePorts
                                 WHERE NOT PortName IS NULL
                                   AND NOT Country IS NULL
                                 UNION
                                 SELECT DISTINCT PORT_NAME AS home_port,
                                                 COUNTRY   AS country
                                 FROM LIFEBOAT_HOME_PORT_REGISTRY
                                 WHERE NOT PORT_NAME IS NULL
                                   AND NOT COUNTRY IS NULL),
     water_body_counts AS (SELECT country,
                                  COUNT(DISTINCT water_body) AS water_body_count
                           FROM water_body_country_pairs
                           GROUP BY country),
     home_port_counts AS (SELECT country,
                                 COUNT(DISTINCT home_port) AS home_port_count
                          FROM home_port_country_pairs
                          GROUP BY country)
SELECT c.country          AS country,
       w.water_body_count AS water_body_count,
       h.home_port_count  AS home_port_count
FROM countries AS c
         JOIN water_body_counts AS w
              ON c.country = w.country
         JOIN home_port_counts AS h
              ON c.country = h.country
ORDER BY c.country
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`

## Difficulty

`hard`

# Query #50

## Idealistic Query

```sql
SELECT crossing_name,
       country,
       opening_year,
       crossed_feature,
       crossing_type
FROM crossings
WHERE NOT opening_year IS NULL
ORDER BY country,
         opening_year,
         crossing_name
```

## Executable Golden Query

```sql
WITH all_crossings AS (SELECT BridgeName      AS crossing_name,
                              Country         AS country,
                              COALESCE(
                                      TRY_CAST(NULLIF(REGEXP_EXTRACT(OfficialOpeningDate, '([0-9]{4})', 1), '') AS INT),
                                      TRY_CAST(NULLIF(REGEXP_EXTRACT(InceptionDate, '([0-9]{4})', 1), '') AS INT)
                              )               AS opening_year,
                              WaterwayCrossed AS crossed_feature,
                              BridgeType      AS crossing_type
                       FROM BridgesAndCrossings
                       UNION ALL
                       SELECT BRIDGE_NAME                         AS crossing_name,
                              COUNTRY                             AS country,
                              TRY_CAST(YEAR_OF_COMPLETION AS INT) AS opening_year,
                              RIVER_CROSSED                       AS crossed_feature,
                              BRIDGE_TYPE                         AS crossing_type
                       FROM BRUNEL_BRIDGES)
SELECT DISTINCT crossing_name   AS crossing_name,
                country         AS country,
                opening_year    AS opening_year,
                crossed_feature AS crossed_feature,
                crossing_type   AS crossing_type
FROM all_crossings
WHERE NOT opening_year IS NULL
ORDER BY country,
         opening_year,
         crossing_name
```

## Challenge Tags

`misnaming`, `column_mismatch`, `vertical_table_mismatch`, `missing_computation`, `noisy_data`

## Difficulty

`easy`