# Request body formats 
# FastAPI checks incoming JSON against these & returns error if a field is missing/wrong type

from datetime import date
from pydantic import BaseModel, Field

# Body for POST /auth/register and POST /auth/login
class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


# Body for POST /food-items
# NOTE: Lot code and best-by date are not sent here; they are asked for later only if a recall match needs them.
# Same length limits as the matching worker (workers/matching_worker.py)
class FoodItemCreate(BaseModel):
    barcode: str = Field(max_length=20)
    product_name: str | None = Field(default=None, max_length=500)
    brand: str | None = Field(default=None, max_length=300)
    package_size: str | None = Field(default=None, max_length=200)

# Body for PATCH /food-items/{item_id} (editing a saved item)
# The edit form always sends every field, so a blank field clears that value
# Barcode is not editable; delete and re-add the item to change it
class FoodItemUpdate(BaseModel):
    # Same length limits as the matching worker (workers/matching_worker.py)
    product_name: str = Field(max_length=500)  # Required: matching needs a name
    brand: str | None = Field(default=None, max_length=300)
    package_size: str | None = Field(default=None, max_length=200)
    lot_code: str | None = Field(default=None, max_length=300)
    best_by_date: date | None = None  # "YYYY-MM-DD" from the date picker