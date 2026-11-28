# Product lookup by barcode
# Currently, runs immediately. Will be changed later!!

from fastapi import APIRouter, HTTPException # For related endpoints, error responses
from ..services.lookup import ProductLookupError, lookup_product

# Creates the group of product routes: 
# prefix: added to the front of every route in this file -> /products/...
# tags: only groups these endpoints under "Products" on the /docs page
# main.py registers this router with app.include_router(products_router)
router = APIRouter(
    prefix="/products",
    tags=["Products"],
)

# lookup_product() waits on Open Food Facts, so FastAPI runs it in a worker thread and server can keep answering other requests while it waits
@router.get("/{barcode}")
def get_product(barcode: str):
    try:
        return lookup_product(barcode) # Success
    except ProductLookupError as error: # Failure
        raise HTTPException(
            status_code=error.status_code,
            detail=error.message,
        )