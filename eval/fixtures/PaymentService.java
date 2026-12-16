package com.example.payments;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class PaymentService {
    private final LedgerClient ledgerClient;

    public PaymentService(LedgerClient ledgerClient) {
        this.ledgerClient = ledgerClient;
    }

    @Transactional
    public String charge(String accountId, long amountCents) {
        if (amountCents <= 0) {
            throw new IllegalArgumentException("amountCents must be positive");
        }
        long feeCents = Math.max(10L, amountCents / 50L);
        return ledgerClient.debit(accountId, amountCents + feeCents);
    }

    @Transactional(readOnly = true)
    public long getBalance(String accountId) {
        return ledgerClient.fetchBalance(accountId);
    }
}
