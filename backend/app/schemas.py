# Request body formats 
# FastAPI checks incoming JSON against these & returns error if a field is missing/wrong type

from pydantic import BaseModel, Field

# Body for POST /auth/register and POST /auth/login
class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


# Body for POST /food-items
# NOTE: Lot code and best-by date are not sent here; they are asked for later only if a recall match needs them.
class FoodItemCreate(BaseModel):
    barcode: str = Field(max_length=20)
    product_name: str | None = Field(default=None, max_length=500)
    brand: str | None = Field(default=None, max_length=500)
    package_size: str | None = Field(default=None, max_length=100)
