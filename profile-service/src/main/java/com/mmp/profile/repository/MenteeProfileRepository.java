package com.mmp.profile.repository;

import com.mmp.profile.entity.MenteeProfile;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.UUID;

public interface MenteeProfileRepository extends JpaRepository<MenteeProfile, UUID> {

    @Modifying
    @Query(value = """
            INSERT INTO mentee_profiles (user_id, display_name, domain)
            VALUES (:userId, :displayName, :domain)
            ON CONFLICT (user_id) DO NOTHING
            """, nativeQuery = true)
    int insertIfAbsent(@Param("userId") UUID userId,
                       @Param("displayName") String displayName,
                       @Param("domain") String domain);
}
