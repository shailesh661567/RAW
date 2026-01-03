"""Vector Store - ChromaDB integration for semantic search."""

from typing import Optional
import uuid

from app.config import settings

# Lazy load chromadb
_chroma_client = None
_collection = None


def get_chroma_client():
    """Get or create ChromaDB client."""
    global _chroma_client
    if _chroma_client is None:
        import chromadb
        from chromadb.config import Settings as ChromaSettings
        
        _chroma_client = chromadb.Client(ChromaSettings(
            chroma_db_impl="duckdb+parquet",
            persist_directory=str(settings.chroma_persist_dir),
            anonymized_telemetry=False,
        ))
    return _chroma_client


def get_collection(name: str = "cognitive_os"):
    """Get or create a ChromaDB collection."""
    global _collection
    if _collection is None:
        client = get_chroma_client()
        _collection = client.get_or_create_collection(
            name=name,
            metadata={"description": "Cognitive OS knowledge base"}
        )
    return _collection


class VectorStore:
    """
    Vector store for semantic search over artifacts and insights.
    
    Uses ChromaDB for local persistence and similarity search.
    """
    
    def __init__(self, collection_name: str = "cognitive_os"):
        self.collection_name = collection_name
        self._collection = None
    
    @property
    def collection(self):
        """Lazy load collection."""
        if self._collection is None:
            self._collection = get_collection(self.collection_name)
        return self._collection
    
    def add_document(
        self,
        doc_id: str,
        content: str,
        metadata: Optional[dict] = None,
    ) -> str:
        """
        Add a document to the vector store.
        
        Args:
            doc_id: Unique identifier for the document
            content: Text content to embed
            metadata: Optional metadata dict
            
        Returns:
            The document ID
        """
        self.collection.add(
            documents=[content],
            ids=[doc_id],
            metadatas=[metadata] if metadata else None,
        )
        return doc_id
    
    def add_documents(
        self,
        docs: list[dict],
    ) -> list[str]:
        """
        Add multiple documents to the vector store.
        
        Args:
            docs: List of dicts with 'id', 'content', and optional 'metadata'
            
        Returns:
            List of document IDs
        """
        ids = [d["id"] for d in docs]
        contents = [d["content"] for d in docs]
        metadatas = [d.get("metadata", {}) for d in docs]
        
        self.collection.add(
            documents=contents,
            ids=ids,
            metadatas=metadatas,
        )
        return ids
    
    def search(
        self,
        query: str,
        n_results: int = 10,
        where: Optional[dict] = None,
    ) -> list[dict]:
        """
        Search for similar documents.
        
        Args:
            query: Search query
            n_results: Number of results to return
            where: Optional filter dict
            
        Returns:
            List of results with id, content, metadata, and distance
        """
        results = self.collection.query(
            query_texts=[query],
            n_results=n_results,
            where=where,
        )
        
        # Format results
        formatted = []
        if results["ids"] and results["ids"][0]:
            for i, doc_id in enumerate(results["ids"][0]):
                formatted.append({
                    "id": doc_id,
                    "content": results["documents"][0][i] if results["documents"] else None,
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "distance": results["distances"][0][i] if results["distances"] else 0,
                })
        
        return formatted
    
    def delete_document(self, doc_id: str) -> None:
        """Delete a document from the vector store."""
        self.collection.delete(ids=[doc_id])
    
    def delete_by_metadata(self, where: dict) -> None:
        """Delete documents matching metadata filter."""
        self.collection.delete(where=where)
    
    def get_document(self, doc_id: str) -> Optional[dict]:
        """Get a specific document by ID."""
        results = self.collection.get(ids=[doc_id])
        
        if results["ids"]:
            return {
                "id": results["ids"][0],
                "content": results["documents"][0] if results["documents"] else None,
                "metadata": results["metadatas"][0] if results["metadatas"] else {},
            }
        return None
    
    def index_artifact_chunks(
        self,
        artifact_id: str,
        run_id: str,
        step_id: str,
        content: str,
        chunk_size: int = 500,
        overlap: int = 50,
    ) -> list[str]:
        """
        Chunk and index an artifact's content.
        
        Args:
            artifact_id: ID of the artifact
            run_id: ID of the run
            step_id: ID of the step
            content: Full content to chunk
            chunk_size: Target size of each chunk
            overlap: Overlap between chunks
            
        Returns:
            List of chunk IDs
        """
        chunks = self._chunk_text(content, chunk_size, overlap)
        
        docs = []
        for i, chunk in enumerate(chunks):
            chunk_id = f"{artifact_id}_chunk_{i}"
            docs.append({
                "id": chunk_id,
                "content": chunk,
                "metadata": {
                    "artifact_id": artifact_id,
                    "run_id": run_id,
                    "step_id": step_id,
                    "chunk_index": i,
                    "type": "artifact_chunk",
                },
            })
        
        if docs:
            self.add_documents(docs)
        
        return [d["id"] for d in docs]
    
    def index_insight(
        self,
        insight_id: str,
        run_id: str,
        step_id: str,
        statement: str,
        kind: str,
    ) -> str:
        """
        Index an insight for semantic search.
        
        Args:
            insight_id: ID of the insight
            run_id: ID of the run
            step_id: ID of the step
            statement: The insight statement
            kind: Type of insight
            
        Returns:
            The document ID
        """
        return self.add_document(
            doc_id=insight_id,
            content=statement,
            metadata={
                "run_id": run_id,
                "step_id": step_id,
                "kind": kind,
                "type": "insight",
            },
        )
    
    def search_insights(
        self,
        query: str,
        run_id: Optional[str] = None,
        kind: Optional[str] = None,
        n_results: int = 10,
    ) -> list[dict]:
        """
        Search for similar insights.
        
        Args:
            query: Search query
            run_id: Optional filter by run
            kind: Optional filter by insight kind
            n_results: Number of results
            
        Returns:
            List of matching insights
        """
        where = {"type": "insight"}
        if run_id:
            where["run_id"] = run_id
        if kind:
            where["kind"] = kind
        
        return self.search(query, n_results=n_results, where=where)
    
    def search_artifacts(
        self,
        query: str,
        run_id: Optional[str] = None,
        n_results: int = 10,
    ) -> list[dict]:
        """
        Search for similar artifact chunks.
        
        Args:
            query: Search query
            run_id: Optional filter by run
            n_results: Number of results
            
        Returns:
            List of matching chunks
        """
        where = {"type": "artifact_chunk"}
        if run_id:
            where["run_id"] = run_id
        
        return self.search(query, n_results=n_results, where=where)
    
    def _chunk_text(
        self,
        text: str,
        chunk_size: int,
        overlap: int,
    ) -> list[str]:
        """Split text into overlapping chunks."""
        chunks = []
        
        # Split by paragraphs first
        paragraphs = text.split("\n\n")
        
        current_chunk = ""
        for para in paragraphs:
            if len(current_chunk) + len(para) < chunk_size:
                current_chunk += para + "\n\n"
            else:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                current_chunk = para + "\n\n"
        
        if current_chunk:
            chunks.append(current_chunk.strip())
        
        # If chunks are still too big, split further
        final_chunks = []
        for chunk in chunks:
            if len(chunk) > chunk_size * 1.5:
                # Split by sentences
                sentences = chunk.replace(". ", ".|").split("|")
                sub_chunk = ""
                for sent in sentences:
                    if len(sub_chunk) + len(sent) < chunk_size:
                        sub_chunk += sent + " "
                    else:
                        if sub_chunk:
                            final_chunks.append(sub_chunk.strip())
                        sub_chunk = sent + " "
                if sub_chunk:
                    final_chunks.append(sub_chunk.strip())
            else:
                final_chunks.append(chunk)
        
        return final_chunks



