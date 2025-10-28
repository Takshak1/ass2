#!/usr/bin/env python3
import dns.resolver
import time, os

QUERY_FILE = "/home/mininet/ass_2/queries2.txt"
OUTPUT_FILE = "/home/mininet/ass_2/h24_results.csv"

def resolve_domain(domain):
    resolver = dns.resolver.Resolver()
    resolver.timeout = 3
    resolver.lifetime = 3
    try:
        start = time.perf_counter()
        answer = resolver.resolve(domain, "A")
        elapsed = (time.perf_counter() - start) * 1000
        ips = [rdata.address for rdata in answer]
        return ips, elapsed
    except Exception as e:
        return None, None

def main():
    if not os.path.exists(QUERY_FILE):
        print(f"[ERROR] Query file not found: {QUERY_FILE}")
        return

    with open(QUERY_FILE) as f:
        queries = [line.strip() for line in f if line.strip()]

    total = len(queries)
    print(f"Running {total} DNS queries from {QUERY_FILE}...\n")

    success = 0
    fail = 0
    total_latency = 0.0

    for i, domain in enumerate(queries, start=1):
        ips, latency = resolve_domain(domain)
        if ips:
            print(f"[{i}/{total}] {domain} -> {', '.join(ips)} ({latency:.1f} ms)")
            success += 1
            total_latency += latency
        else:
            print(f"[{i}/{total}] {domain} -> FAIL")
            fail += 1

        time.sleep(0.3)  # small delay between queries

    avg_latency = total_latency / success if success > 0 else 0.0

    print("\n=== Summary ===")
    print(f"Total queries: {total}")
    print(f"Successful: {success}")
    print(f"Failed: {fail}")
    print(f"Average latency: {avg_latency:.2f} ms")

    # Save results to CSV
    with open(OUTPUT_FILE, "a") as f:
        f.write(f"H1,{total},{success},{fail},{avg_latency:.2f}\n")

    print(f"\nResults saved to {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
