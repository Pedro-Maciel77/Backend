from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pymongo import MongoClient
from types import SimpleNamespace
from uuid import uuid4
from bson import ObjectId
from typing import Optional
import os
from dotenv import load_dotenv

load_dotenv()

app = FastAPI()


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


MONGO_URL = os.getenv("MONGO_URL", "mongodb+srv://ph385574:ph385574@phcluster.jn8qi7l.mongodb.net/?appName=phcluster")

# Try to connect to MongoDB; if it fails, fall back to an in-memory collection
def _make_inmemory_collection():
    class InMemoryCollection:
        def __init__(self):
            self._data = []

        def insert_one(self, doc):
            _id = str(uuid4())
            stored = dict(doc)
            stored["_id"] = _id
            self._data.append(stored)
            return SimpleNamespace(inserted_id=_id)

        def find(self):
            for item in list(self._data):
                yield item

        def find_one(self, query):
            if "_id" in query:
                for item in self._data:
                    if str(item.get("_id")) == str(query["_id"]):
                        return item
                return None
            # simple match on keys
            for item in self._data:
                ok = True
                for k, v in query.items():
                    if item.get(k) != v:
                        ok = False
                        break
                if ok:
                    return item
            return None

        def update_one(self, filter_q, update_q):
            doc = self.find_one(filter_q)
            if not doc:
                return SimpleNamespace(matched_count=0)
            if "$set" in update_q:
                for k, v in update_q["$set"].items():
                    doc[k] = v
            return SimpleNamespace(matched_count=1)

        def delete_one(self, filter_q):
            doc = self.find_one(filter_q)
            if not doc:
                return SimpleNamespace(deleted_count=0)
            self._data = [d for d in self._data if d.get("_id") != doc.get("_id")]
            return SimpleNamespace(deleted_count=1)

    return InMemoryCollection()

try:
    client = MongoClient(MONGO_URL, serverSelectionTimeoutMS=5000)
    # force server selection / connection check
    client.server_info()
    db = client.contacts_db
    contacts_collection = db.contacts
except Exception:
    contacts_collection = _make_inmemory_collection()


class Contact(BaseModel):
    name: str
    phone: str
    email: str

class ContactUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None


def contact_helper(contact) -> dict:
    return {
        "id": str(contact["_id"]),
        "name": contact["name"],
        "phone": contact["phone"],
        "email": contact["email"]
    }

@app.get("/")
def read_root():
    return {"message": "Contacts API"}


@app.post("/api/contacts")
def create_contact(contact: Contact):
    contact_dict = contact.dict()
    result = contacts_collection.insert_one(contact_dict)
    new_contact = contacts_collection.find_one({"_id": result.inserted_id})
    return contact_helper(new_contact)


@app.get("/api/contacts")
def get_contacts():
    contacts = []
    for contact in contacts_collection.find():
        contacts.append(contact_helper(contact))
    return contacts

@app.get("/api/contacts/{contact_id}")
def get_contact(contact_id: str):
    try:
        contact = contacts_collection.find_one({"_id": ObjectId(contact_id)})
        if contact:
            return contact_helper(contact)
        raise HTTPException(status_code=404, detail="Contato não encontrado")
    except HTTPException:
        raise
    except:
        raise HTTPException(status_code=400, detail="ID inválido")

@app.put("/api/contacts/{contact_id}")
def update_contact(contact_id: str, contact: ContactUpdate):
    try:
        update_data = {k: v for k, v in contact.dict().items() if v is not None}
        if not update_data:
            raise HTTPException(status_code=400, detail="Nenhum dado para atualizar")
        
        result = contacts_collection.update_one(
            {"_id": ObjectId(contact_id)},
            {"$set": update_data}
        )
        
        if result.matched_count == 0:
            raise HTTPException(status_code=404, detail="Contato não encontrado")
        
        updated_contact = contacts_collection.find_one({"_id": ObjectId(contact_id)})
        return contact_helper(updated_contact)
    except HTTPException:
        raise
    except:
        raise HTTPException(status_code=400, detail="ID inválido")

@app.delete("/api/contacts/{contact_id}")
def delete_contact(contact_id: str):
    try:
        result = contacts_collection.delete_one({"_id": ObjectId(contact_id)})
        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Contato não encontrado")
        return {"message": "Contato deletado com sucesso"}
    except HTTPException:
        raise
    except:
        raise HTTPException(status_code=400, detail="ID inválido")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)