// Copyright (c) Microsoft Corporation.
// Licensed under the MIT License.

package com.microsoft.azure.kusto.data;

import com.microsoft.azure.kusto.data.auth.ConnectionStringBuilder;

import org.junit.jupiter.api.Assertions;
import org.junit.jupiter.api.Test;

public class KustoClientPublicBehaviorTest {
    @Test
    void rejectsEmptyCommandsBeforeMakingARequest() throws Exception {
        Client client = ClientFactory.createClient(
                ConnectionStringBuilder.createWithAadAccessTokenAuthentication(
                        "http://localhost", "unused-token"));

        Assertions.assertThrows(IllegalArgumentException.class, () -> client.execute(""));
    }
}
