import your_rag_script
import sys

def main():
    limit = None
    if len(sys.argv) > 1:
        try:
            limit = int(sys.argv[1])
            print(f"Limiting rebuild to {limit} files for testing.")
        except ValueError:
            print(f"Usage: python rebuild_db.py [limit_number_of_files]")
            return

    your_rag_script.clear_vector_store()
    your_rag_script.initialize_vector_store(max_files=limit)
    print("Database rebuild complete.")

if __name__ == "__main__":
    main()
