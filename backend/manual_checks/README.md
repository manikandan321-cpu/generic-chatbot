# Legacy manual Qdrant demos

These scripts are not automated tests. They expect old product-guide sample
data and can perform operations directly against the configured Qdrant database.

Do not run them against production or shared knowledge storage.
store_demo.py requires an explicit safety opt-in before it can delete the
application_knowledge collection.
