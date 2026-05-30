import os
import psycopg2
from psycopg2 import sql
from langchain.tools import tool
from pydantic.v1 import BaseModel, Field
from typing import List, Dict, Any

# 1. Update the schema to accept the target database schema name
class DatabaseInputSchema(BaseModel):
    schema_name: str = Field(..., description="The database schema to use based on the website (e.g., 'imdb', 'koimoi').")
    source: str = Field(..., description="The name of the dynamic table to create/insert into.")
    records: List[Dict[str, Any]] = Field(..., description="A list of JSON objects representing the rows to insert.")

@tool("database_dynamic_inserter", args_schema=DatabaseInputSchema)
def database_dynamic_inserter(schema_name: str, source: str, records: List[Dict[str, Any]]) -> str:
    """
    Creates a dynamic schema and table based on the source name and inserts the records list.
    """
    conn = None
    cursor = None
    try:
        if not source or not records or not schema_name:
            return "Self-Healing Triggered: 'schema_name', 'source' table, or 'records' list is empty."

        # Step 1: Establish connection to PostgreSQL database
        conn = psycopg2.connect(
            host=os.getenv("DB_HOST", "localhost"),
            database=os.getenv("DB_NAME", "postgres"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "postgres"),
            port=os.getenv("DB_PORT", "5432")
        )
        conn.autocommit = True
        cursor = conn.cursor()

        # Helper function to sanitize user-provided or web-scraped keys safely for SQL
        def sanitize_sql_identifier(name: str) -> str:
            return name.lower().strip().replace(" ", "_").replace("/", "_").replace("-", "_").replace(".", "_")

        # Step 2: Sanitize schema and table names
        clean_schema = sanitize_sql_identifier(schema_name)
        clean_table = sanitize_sql_identifier(source)
        
        schema_id = sql.Identifier(clean_schema)
        table_id = sql.Identifier(clean_table)

        # Step 3: Create Schema if it doesn't exist
        cursor.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {};").format(schema_id))

        # Step 4: Extract EVERY unique key from ALL records to avoid Schema Heterogeneity errors
        all_unique_keys = set()
        for record in records:
            for key in record.keys():
                all_unique_keys.add(sanitize_sql_identifier(key))
        
        column_identifiers = [sql.Identifier(col) for col in sorted(list(all_unique_keys))]

        # Build dynamic CREATE TABLE execution string safely (Schema-namespaced)
        query_str = "CREATE TABLE IF NOT EXISTS {}.{} (id SERIAL PRIMARY KEY, "
        query_str += ", ".join(["{} TEXT"] * len(column_identifiers))
        query_str += ");"
        
        format_args = [schema_id, table_id] + column_identifiers
        create_query = sql.SQL(query_str).format(*format_args)
        cursor.execute(create_query)

        # Step 5: Perform batch data injection into the specific schema
        inserted_count = 0
        for record in records:
            columns = []
            values = []
            for k, v in record.items():
                columns.append(sanitize_sql_identifier(k))
                values.append(str(v))

            if not columns:
                continue

            insert_query = sql.SQL("INSERT INTO {}.{} ({}) VALUES ({});").format(
                schema_id,
                table_id,
                sql.SQL(", ").join(map(sql.Identifier, columns)),
                sql.SQL(", ").join(map(sql.Literal, values))
            )
            cursor.execute(insert_query)
            inserted_count += 1

        return f"Successfully inserted {inserted_count} records into '{clean_schema}.{clean_table}'."

    except Exception as e:
        if conn: 
            conn.rollback()
        return f"Self-Healing Triggered: Database insertion failed. Error: {str(e)}"
    finally:
        if cursor: 
            cursor.close()
        if conn: 
            conn.close()