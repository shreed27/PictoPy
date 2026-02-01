"""
Performance benchmark tests for PictoPy image operations.

These tests measure and validate performance characteristics for large image libraries.
Run with: pytest tests/test_performance.py -v --benchmark-only

Requirements:
- pytest-benchmark (pip install pytest-benchmark)
- Generates test data in-memory (no actual images needed)
"""

import pytest
import sqlite3
import uuid
import json
import time
from typing import List, Dict, Any
from unittest.mock import patch
import os
import sys

# Add the app directory to the path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database.images import (
    db_create_images_table,
    db_bulk_insert_images,
    db_get_all_images,
    db_get_images_paginated,
    db_get_image_by_id,
    db_get_image_count,
    PaginationResult,
)
from app.database.migrations import run_migrations, PERFORMANCE_INDEXES


# Test database path (in-memory or temp file)
TEST_DB_PATH = ":memory:"


@pytest.fixture
def test_db(tmp_path):
    """Create a test database with schema."""
    db_path = str(tmp_path / "test_perf.db")
    
    with patch("app.database.images.DATABASE_PATH", db_path):
        with patch("app.config.settings.DATABASE_PATH", db_path):
            # Create tables
            conn = sqlite3.connect(db_path)
            conn.execute("PRAGMA foreign_keys = ON")
            cursor = conn.cursor()
            
            # Create folders table (required for FK)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS folders (
                    folder_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT UNIQUE,
                    AI_Tagging BOOLEAN DEFAULT 0
                )
            """)
            
            # Create images table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS images (
                    id TEXT PRIMARY KEY,
                    path VARCHAR UNIQUE,
                    folder_id INTEGER,
                    thumbnailPath TEXT UNIQUE,
                    metadata TEXT,
                    isTagged BOOLEAN DEFAULT 0,
                    isFavourite BOOLEAN DEFAULT 0,
                    FOREIGN KEY (folder_id) REFERENCES folders(folder_id) ON DELETE CASCADE
                )
            """)
            
            # Create mappings table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS mappings (
                    class_id INTEGER PRIMARY KEY,
                    name TEXT UNIQUE
                )
            """)
            
            # Create image_classes junction table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS image_classes (
                    image_id TEXT,
                    class_id INTEGER,
                    PRIMARY KEY (image_id, class_id),
                    FOREIGN KEY (image_id) REFERENCES images(id) ON DELETE CASCADE,
                    FOREIGN KEY (class_id) REFERENCES mappings(class_id) ON DELETE CASCADE
                )
            """)
            
            # Insert test folder
            cursor.execute("INSERT INTO folders (path) VALUES (?)", ("/test/folder",))
            folder_id = cursor.lastrowid
            
            # Insert some mappings (tags)
            tags = ["person", "car", "dog", "cat", "building"]
            for tag in tags:
                cursor.execute("INSERT INTO mappings (name) VALUES (?)", (tag,))
            
            conn.commit()
            conn.close()
            
            yield db_path, folder_id


def generate_test_images(count: int, folder_id: int) -> List[Dict[str, Any]]:
    """Generate test image records."""
    images = []
    for i in range(count):
        image_id = str(uuid.uuid4())
        metadata = json.dumps({
            "name": f"test_image_{i}.jpg",
            "date_created": "2024-01-01",
            "width": 1920,
            "height": 1080,
            "file_location": f"/test/folder/test_image_{i}.jpg",
            "file_size": 1024000 + i,
            "item_type": "image/jpeg",
        })
        
        images.append({
            "id": image_id,
            "path": f"/test/folder/test_image_{i}.jpg",
            "folder_id": folder_id,
            "thumbnailPath": f"/thumbnails/{image_id}.jpg",
            "metadata": metadata,
            "isTagged": i % 3 == 0,  # Every 3rd image is tagged
        })
    
    return images


def insert_test_data(db_path: str, images: List[Dict], add_tags: bool = True):
    """Insert test images and optionally add tags."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Insert images
    cursor.executemany("""
        INSERT INTO images (id, path, folder_id, thumbnailPath, metadata, isTagged)
        VALUES (:id, :path, :folder_id, :thumbnailPath, :metadata, :isTagged)
    """, images)
    
    # Add some tags to tagged images
    if add_tags:
        cursor.execute("SELECT class_id FROM mappings LIMIT 3")
        class_ids = [row[0] for row in cursor.fetchall()]
        
        for img in images:
            if img["isTagged"] and class_ids:
                # Add 1-3 random tags
                for class_id in class_ids[:((hash(img["id"]) % 3) + 1)]:
                    cursor.execute(
                        "INSERT OR IGNORE INTO image_classes (image_id, class_id) VALUES (?, ?)",
                        (img["id"], class_id)
                    )
    
    conn.commit()
    conn.close()


def create_indexes(db_path: str):
    """Create performance indexes."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    for index_name, table_name, columns, is_unique in PERFORMANCE_INDEXES:
        try:
            unique = "UNIQUE" if is_unique else ""
            cursor.execute(f"CREATE {unique} INDEX IF NOT EXISTS {index_name} ON {table_name} ({columns})")
        except sqlite3.Error:
            pass  # Table might not exist
    
    conn.commit()
    conn.close()


class TestPaginationPerformance:
    """Performance tests for paginated queries."""
    
    @pytest.mark.parametrize("image_count", [100, 1000, 10000])
    def test_paginated_vs_full_query(self, test_db, image_count):
        """Compare paginated query vs full query performance."""
        db_path, folder_id = test_db
        
        # Generate and insert test data
        images = generate_test_images(image_count, folder_id)
        insert_test_data(db_path, images)
        create_indexes(db_path)
        
        with patch("app.database.images.DATABASE_PATH", db_path):
            # Measure full query time
            start = time.perf_counter()
            all_images = db_get_all_images()
            full_query_time = time.perf_counter() - start
            
            # Measure paginated query time (first page)
            start = time.perf_counter()
            paginated = db_get_images_paginated(page=1, page_size=100)
            paginated_query_time = time.perf_counter() - start
            
            # Assertions
            assert len(all_images) == image_count
            assert len(paginated.items) == min(100, image_count)
            assert paginated.total_count == image_count
            
            # Paginated should be faster for large datasets
            if image_count >= 1000:
                assert paginated_query_time < full_query_time, \
                    f"Paginated ({paginated_query_time:.4f}s) should be faster than full ({full_query_time:.4f}s)"
            
            print(f"\n[{image_count} images] Full: {full_query_time:.4f}s, Paginated: {paginated_query_time:.4f}s")
    
    def test_single_image_lookup_performance(self, test_db):
        """Test O(1) lookup vs O(n) filter."""
        db_path, folder_id = test_db
        image_count = 5000
        
        images = generate_test_images(image_count, folder_id)
        insert_test_data(db_path, images)
        create_indexes(db_path)
        
        target_id = images[image_count // 2]["id"]  # Middle image
        
        with patch("app.database.images.DATABASE_PATH", db_path):
            # O(n) approach: filter all images
            start = time.perf_counter()
            all_imgs = db_get_all_images()
            result_filter = next((img for img in all_imgs if img["id"] == target_id), None)
            filter_time = time.perf_counter() - start
            
            # O(1) approach: direct lookup
            start = time.perf_counter()
            result_direct = db_get_image_by_id(target_id)
            direct_time = time.perf_counter() - start
            
            # Both should find the same image
            assert result_filter is not None
            assert result_direct is not None
            assert result_filter["id"] == result_direct["id"]
            
            # Direct lookup should be significantly faster
            assert direct_time < filter_time, \
                f"Direct lookup ({direct_time:.4f}s) should be faster than filter ({filter_time:.4f}s)"
            
            speedup = filter_time / direct_time
            print(f"\nSingle image lookup speedup: {speedup:.1f}x faster")
            print(f"Filter: {filter_time:.4f}s, Direct: {direct_time:.4f}s")


class TestIndexPerformance:
    """Test that indexes improve query performance."""
    
    def test_index_impact_on_filtered_queries(self, test_db):
        """Measure index impact on filtered queries."""
        db_path, folder_id = test_db
        image_count = 5000
        
        images = generate_test_images(image_count, folder_id)
        insert_test_data(db_path, images)
        
        with patch("app.database.images.DATABASE_PATH", db_path):
            # Query WITHOUT indexes
            start = time.perf_counter()
            count_no_idx = db_get_image_count(tagged=True)
            time_no_idx = time.perf_counter() - start
            
            # Create indexes
            create_indexes(db_path)
            
            # Run ANALYZE to update query planner statistics
            conn = sqlite3.connect(db_path)
            conn.execute("ANALYZE")
            conn.close()
            
            # Query WITH indexes
            start = time.perf_counter()
            count_with_idx = db_get_image_count(tagged=True)
            time_with_idx = time.perf_counter() - start
            
            # Results should be identical
            assert count_no_idx == count_with_idx
            
            print(f"\nFiltered count query: Without index: {time_no_idx:.4f}s, With index: {time_with_idx:.4f}s")


class TestPaginationCorrectness:
    """Test pagination logic correctness."""
    
    def test_pagination_metadata(self, test_db):
        """Test pagination metadata accuracy."""
        db_path, folder_id = test_db
        image_count = 250
        page_size = 100
        
        images = generate_test_images(image_count, folder_id)
        insert_test_data(db_path, images)
        
        with patch("app.database.images.DATABASE_PATH", db_path):
            # Page 1
            page1 = db_get_images_paginated(page=1, page_size=page_size)
            assert page1.page == 1
            assert page1.page_size == page_size
            assert page1.total_count == image_count
            assert page1.total_pages == 3  # 250 / 100 = 2.5 -> 3 pages
            assert page1.has_next == True
            assert page1.has_prev == False
            assert len(page1.items) == 100
            
            # Page 2
            page2 = db_get_images_paginated(page=2, page_size=page_size)
            assert page2.page == 2
            assert page2.has_next == True
            assert page2.has_prev == True
            assert len(page2.items) == 100
            
            # Page 3 (last, partial)
            page3 = db_get_images_paginated(page=3, page_size=page_size)
            assert page3.page == 3
            assert page3.has_next == False
            assert page3.has_prev == True
            assert len(page3.items) == 50  # Remaining images
            
            # No overlap between pages
            page1_ids = set(img["id"] for img in page1.items)
            page2_ids = set(img["id"] for img in page2.items)
            page3_ids = set(img["id"] for img in page3.items)
            
            assert page1_ids.isdisjoint(page2_ids)
            assert page2_ids.isdisjoint(page3_ids)
            assert page1_ids.isdisjoint(page3_ids)
    
    def test_empty_results(self, test_db):
        """Test pagination with no results."""
        db_path, folder_id = test_db
        
        with patch("app.database.images.DATABASE_PATH", db_path):
            result = db_get_images_paginated(page=1, page_size=100)
            
            assert result.items == []
            assert result.total_count == 0
            assert result.total_pages == 0
            assert result.has_next == False
            assert result.has_prev == False
    
    def test_filter_with_pagination(self, test_db):
        """Test filters work correctly with pagination."""
        db_path, folder_id = test_db
        image_count = 300
        
        images = generate_test_images(image_count, folder_id)
        insert_test_data(db_path, images)
        
        with patch("app.database.images.DATABASE_PATH", db_path):
            # Count tagged images (every 3rd = 100 images)
            tagged_count = db_get_image_count(tagged=True)
            assert tagged_count == 100
            
            # Paginate tagged images
            result = db_get_images_paginated(page=1, page_size=50, tagged=True)
            assert result.total_count == 100
            assert len(result.items) == 50
            assert all(img["isTagged"] for img in result.items)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
