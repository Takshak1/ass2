#!/usr/bin/env python3
import dns.resolver
import dns.message
import dns.query
import dns.name
import time
import os
from datetime import datetime

QUERY_FILE = "queries2.txt"
RESULT_FILE = "/home/mininet/ass_2/h2_results.csv"
LOG_FILE = "/home/mininet/ass_2/dns_log2.txt"

# Optional: simple in-memory cache
cache = {}

# Root servers (for iterative resolution demo)
ROOT_SERVERS = [
    "198.41.0.4",      # a.root-servers.net
    "199.9.14.201",    # b.root-servers.net
    "192.33.4.12",     # c.root-servers.net
]

def log_entry(entry: str):
    """Append log entries to a file."""
    with open(LOG_FILE, "a") as log:
        log.write(entry + "\n")

def iterative_resolve(domain):
    """Custom iterative resolver with detailed logging."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total_start = time.perf_counter()
    resolution_mode = "Iterative"

    if domain in cache:
        log_entry(f"{timestamp} | {domain} | {resolution_mode} | CACHE | Step: Cache | Response: {cache[domain]} | RTT: 0 ms | Total: 0 ms | Cache HIT")
        return cache[domain], 0.0, "HIT"

    current_domain = dns.name.from_text(domain)
    query_name = current_domain
    response_ips = None
    total_rtt = 0.0

    # Step 1: Root lookup
    for root_ip in ROOT_SERVERS:
        step_start = time.perf_counter()
        try:
            query = dns.message.make_query(query_name, dns.rdatatype.A)
            response = dns.query.udp(query, root_ip, timeout=3)
            step_rtt = (time.perf_counter() - step_start) * 1000
            total_rtt += step_rtt
            log_entry(f"{timestamp} | {domain} | {resolution_mode} | {root_ip} | Step: Root | Response: Referral | RTT: {step_rtt:.2f} ms | Cache MISS")
            
            # Get TLD server from additional section
            if response.additional:
                for rr in response.additional:
                    if rr.rdtype == dns.rdatatype.A:
                        tld_ip = rr.items[0].address
                        break
                else:
                    continue
                break
        except Exception as e:
            log_entry(f"{timestamp} | {domain} | {resolution_mode} | {root_ip} | Step: Root | Response: FAIL ({e}) | RTT: - | Cache MISS")
            continue
    else:
        return None, total_rtt, "MISS"

    # Step 2: TLD lookup
    try:
        step_start = time.perf_counter()
        query = dns.message.make_query(query_name, dns.rdatatype.A)
        response = dns.query.udp(query, tld_ip, timeout=3)
        step_rtt = (time.perf_counter() - step_start) * 1000
        total_rtt += step_rtt
        log_entry(f"{timestamp} | {domain} | {resolution_mode} | {tld_ip} | Step: TLD | Response: Referral | RTT: {step_rtt:.2f} ms | Cache MISS")

        # Get authoritative server
        auth_ip = None
        if response.additional:
            for rr in response.additional:
                if rr.rdtype == dns.rdatatype.A:
                    auth_ip = rr.items[0].address
                    break
    except Exception as e:
        log_entry(f"{timestamp} | {domain} | {resolution_mode} | {tld_ip} | Step: TLD | Response: FAIL ({e}) | RTT: - | Cache MISS")
        return None, total_rtt, "MISS"

    # Step 3: Authoritative lookup
    try:
        step_start = time.perf_counter()
        query = dns.message.make_query(query_name, dns.rdatatype.A)
        response = dns.query.udp(query, auth_ip, timeout=3)
        step_rtt = (time.perf_counter() - step_start) * 1000
        total_rtt += step_rtt

        if response.answer:
            response_ips = [rdata.address for rr in response.answer for rdata in rr.items if rr.rdtype == dns.rdatatype.A]
            log_entry(f"{timestamp} | {domain} | {resolution_mode} | {auth_ip} | Step: Authoritative | Response: {response_ips} | RTT: {step_rtt:.2f} ms | Cache MISS")
        else:
            log_entry(f"{timestamp} | {domain} | {resolution_mode} | {auth_ip} | Step: Authoritative | Response: NO ANSWER | RTT: {step_rtt:.2f} ms | Cache MISS")

    except Exception as e:
        log_entry(f"{timestamp} | {domain} | {resolution_mode} | {auth_ip} | Step: Authoritative | Response: FAIL ({e}) | RTT: - | Cache MISS")

    total_time = (time.perf_counter() - total_start) * 1000
    if response_ips:
        cache[domain] = response_ips
        log_entry(f"{timestamp} | {domain} | TOTAL | TotalTime: {total_time:.2f} ms | Cache Stored\n")
    else:
        log_entry(f"{timestamp} | {domain} | TOTAL | TotalTime: {total_time:.2f} ms | No Response\n")

    return response_ips, total_time, "MISS"

def main():
    if not os.path.exists(QUERY_FILE):
        print(f"[ERROR] Query file not found: {QUERY_FILE}")
        return

    with open(QUERY_FILE) as f:
        queries = [line.strip() for line in f if line.strip()]

    total = len(queries)
    print(f"Running {total} DNS queries...\n")

    success, fail, total_latency = 0, 0, 0.0

    for i, domain in enumerate(queries, 1):
        ips, latency, cache_status = iterative_resolve(domain)
        if ips:
            print(f"[{i}/{total}] {domain} -> {', '.join(ips)} ({latency:.1f} ms, {cache_status})")
            success += 1
            total_latency += latency
        else:
            print(f"[{i}/{total}] {domain} -> FAIL")
            fail += 1
        time.sleep(0.3)

    avg_latency = total_latency / success if success else 0.0
    with open(RESULT_FILE, "a") as f:
        f.write(f"H1,{total},{success},{fail},{avg_latency:.2f}\n")

    print(f"\nResults saved to {RESULT_FILE}")
    print(f"Detailed log saved to {LOG_FILE}")

if __name__ == "__main__":
    main()
